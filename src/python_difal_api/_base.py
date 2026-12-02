"""Cliente base: certificado e-CNPJ, ambiente e retry."""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from typing import Callable, TypeVar

import requests
import urllib3
from cryptography import x509
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    pkcs12,
)
from zeep.exceptions import TransportError
from zeep.transports import Transport

from .exceptions import DifalCredencialError, DifalSefazError, DifalValidacaoError

logger = logging.getLogger("python_difal_api")

T = TypeVar("T")
AMBIENTES = frozenset({"homologacao", "producao"})
_ERROS_REDE = (requests.RequestException, TransportError, TimeoutError, ConnectionError)


class DifalBase:
    """Carrega o certificado e executa chamadas com retry. Não grava guia."""

    MAX_TENTATIVAS = 5
    ESPERA_MAXIMA_S = 60
    TIMEOUT = 120

    def __init__(
        self,
        certificado: str | None = None,
        senha: str | None = None,
        ambiente: str = "homologacao",
    ) -> None:
        if ambiente not in AMBIENTES:
            raise DifalValidacaoError(
                "ambiente deve ser 'homologacao' ou 'producao'"
            )
        self.ambiente = ambiente
        self.verificar_tls = ambiente == "producao"
        self.max_tentativas = self.MAX_TENTATIVAS
        self._dir = tempfile.TemporaryDirectory(
            prefix="difal-cert-",
            ignore_cleanup_errors=True,
        )
        cert_path, key_path, self.cnpj_certificado = _materializar_certificado(
            _caminho_certificado(certificado),
            _senha_certificado(senha),
            Path(self._dir.name),
        )
        self.session = requests.Session()
        self.session.cert = (str(cert_path), str(key_path))
        self.session.verify = self.verificar_tls
        if not self.verificar_tls:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        self.transport = Transport(
            session=self.session,
            timeout=self.TIMEOUT,
            operation_timeout=self.TIMEOUT,
        )

    @staticmethod
    def _espera(tentativa: int) -> int:
        return min(DifalBase.ESPERA_MAXIMA_S, 2**tentativa)

    def executar(self, operacao: Callable[[], T], *, repetir: bool = True) -> T:
        """Roda a chamada. Repete em erro de rede e HTTP 5xx quando repetir é verdadeiro."""
        tentativas = self.max_tentativas if repetir else 1
        ultimo: Exception | None = None
        for tentativa in range(1, tentativas + 1):
            try:
                return operacao()
            except DifalSefazError:
                raise
            except _ERROS_REDE as exc:
                status = getattr(exc, "status_code", None)
                if isinstance(status, int) and 400 <= status < 500:
                    raise DifalSefazError(str(exc), codigo=str(status)) from exc
                ultimo = exc
                if tentativa == tentativas:
                    break
                espera = self._espera(tentativa)
                logger.warning(
                    "Falha de rede na tentativa %s/%s: %s. Nova tentativa em %ss.",
                    tentativa,
                    tentativas,
                    exc,
                    espera,
                )
                sleep(espera)
        raise DifalSefazError(
            f"Falha após {tentativas} tentativas: {ultimo}"
        ) from ultimo


def _caminho_certificado(certificado: str | None) -> Path:
    caminho = certificado or os.environ.get("DIFAL_CERT_PATH")
    if not caminho or not str(caminho).strip():
        raise DifalCredencialError("DIFAL_CERT_PATH não configurado")
    path = Path(caminho)
    if not path.is_file():
        raise DifalCredencialError(f"Certificado não encontrado: {path}")
    return path


def _senha_certificado(senha: str | None) -> bytes:
    if senha is None:
        senha = os.environ.get("DIFAL_CERT_SENHA")
    if senha is None or senha == "":
        raise DifalCredencialError("DIFAL_CERT_SENHA não configurada")
    return senha.encode("utf-8")


def _materializar_certificado(
    origem: Path, senha: bytes, destino: Path
) -> tuple[Path, Path, str | None]:
    try:
        conteudo = origem.read_bytes()
    except OSError as exc:
        raise DifalCredencialError(f"Não foi possível ler o certificado: {exc}") from exc
    try:
        chave, certificado, _cadeia = pkcs12.load_key_and_certificates(conteudo, senha)
    except (ValueError, TypeError) as exc:
        raise DifalCredencialError(
            "Certificado inválido ou senha incorreta"
        ) from exc
    if chave is None or certificado is None:
        raise DifalCredencialError("O arquivo PFX não contém chave e certificado")
    _recusar_certificado_fora_da_validade(certificado)
    cert_path = destino / "cert.pem"
    key_path = destino / "key.pem"
    cert_path.write_bytes(certificado.public_bytes(Encoding.PEM))
    key_path.write_bytes(
        chave.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    return cert_path, key_path, _cnpj_do_certificado(certificado)


_OID_CNPJ = "2.16.76.1.3.3"


def _cnpj_do_certificado(certificado) -> str | None:
    """CNPJ do otherName exigido pelo DUA-e. Ausente em certificado de teste."""
    try:
        san = certificado.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value
    except x509.ExtensionNotFound:
        return None
    for nome in san:
        if not isinstance(nome, x509.OtherName):
            continue
        if nome.type_id.dotted_string != _OID_CNPJ:
            continue
        texto = nome.value.decode("latin-1", errors="ignore")
        digitos = "".join(caractere for caractere in texto if caractere.isdigit())
        if len(digitos) >= 14:
            return digitos[-14:]
    return None


def _recusar_certificado_fora_da_validade(certificado) -> None:
    agora = datetime.now(timezone.utc)
    inicio = _com_fuso(getattr(certificado, "not_valid_before_utc", None) or certificado.not_valid_before)
    fim = _com_fuso(getattr(certificado, "not_valid_after_utc", None) or certificado.not_valid_after)
    if agora < inicio or agora > fim:
        raise DifalCredencialError(
            f"Certificado fora da validade ({inicio.date().isoformat()} a {fim.date().isoformat()})"
        )


def _com_fuso(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento

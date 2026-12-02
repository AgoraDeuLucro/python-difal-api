from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12

from .exceptions import ErroCertificado, ErroValidacao

AMBIENTES = ("homologacao", "producao")


def resolver_ambiente(ambiente: str | None) -> str:
    ambiente = (ambiente or os.environ.get("DIFAL_AMBIENTE") or "homologacao").lower()
    if ambiente not in AMBIENTES:
        raise ErroValidacao(f"Ambiente inválido: {ambiente!r}. Use {AMBIENTES}.")
    return ambiente


@dataclass
class Certificado:
    """Certificado e-CNPJ (.pfx). Caminho/senha vêm dos argumentos ou do ambiente."""

    caminho: str
    senha: str

    @classmethod
    def carregar(cls, caminho: str | None = None, senha: str | None = None) -> "Certificado":
        caminho = caminho or os.environ.get("DIFAL_CERT_PATH")
        senha = senha if senha is not None else os.environ.get("DIFAL_CERT_PASSWORD")
        if not caminho or senha is None:
            raise ErroCertificado(
                "Informe o certificado e a senha ou defina DIFAL_CERT_PATH e DIFAL_CERT_PASSWORD."
            )
        if not Path(caminho).is_file():
            raise ErroCertificado(f"Arquivo de certificado não encontrado: {caminho}")
        cert = cls(caminho, senha)
        cert._abrir()  # valida cedo
        return cert

    def _abrir(self):
        try:
            return pkcs12.load_key_and_certificates(
                Path(self.caminho).read_bytes(), self.senha.encode()
            )
        except Exception as exc:
            raise ErroCertificado("Não foi possível abrir o .pfx (senha incorreta ou arquivo inválido).") from exc

    def exportar_pem(self) -> tuple[str, str]:
        """Grava cert/chave PEM temporários (0600) para TLS mútuo. Retorna (cert, chave)."""
        chave, cert, _ = self._abrir()
        if chave is None or cert is None:
            raise ErroCertificado("O .pfx não contém chave privada e certificado.")
        pastas = tempfile.mkdtemp(prefix="difal_")
        p_cert, p_key = Path(pastas, "cert.pem"), Path(pastas, "key.pem")
        p_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        p_key.write_bytes(
            chave.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        p_key.chmod(0o600)
        return str(p_cert), str(p_key)

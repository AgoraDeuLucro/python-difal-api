from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree

from python_difal_api.models import DadosGuia

FIXTURES = Path(__file__).parent / "fixtures"
SENHA = "senha-teste"
CHAVE = "35260612345678000199550010000000011234567890"
CNPJ = "12345678000199"


def ler_fixture(nome: str) -> bytes:
    return (FIXTURES / nome).read_bytes()


def dados_guia(**alteracoes) -> DadosGuia:
    base = dict(
        uf_destino="MG",
        valor=Decimal("150.00"),
        chave_nfe=CHAVE,
        vencimento=date(2026, 12, 15),
        cnpj_emitente=CNPJ,
        receita="100102",
        razao_social_emitente="Empresa Exemplo LTDA",
        uf_emitente="SP",
        municipio_emitente="3550308",
        endereco_emitente="Rua Exemplo, 100",
        cep_emitente="01001000",
        referencia=date(2026, 12, 1),
        campos_extras=(),
    )
    base.update(alteracoes)
    return DadosGuia(**base)


def kwargs_transmissao(**alteracoes) -> dict:
    base = dict(
        uf_destino="MG",
        valor="150.00",
        chave_nfe=CHAVE,
        vencimento="2026-12-15",
        cnpj_emitente=CNPJ,
        receita="100102",
        razao_social_emitente="Empresa Exemplo LTDA",
        uf_emitente="SP",
        municipio_emitente="3550308",
        endereco_emitente="Rua Exemplo, 100",
        cep_emitente="01001000",
        referencia="2026-12-01",
    )
    base.update(alteracoes)
    return base


class RespostaSoap:
    def __init__(self, status: int, content: bytes) -> None:
        self.status_code = status
        self.content = content
        self.text = content.decode()


def pfx(destino: Path, *, senha: str = SENHA, valido_ate: datetime | None = None) -> Path:
    agora = datetime.now(timezone.utc)
    fim = valido_ate or (agora + timedelta(days=2))
    inicio = min(agora - timedelta(days=1), fim - timedelta(seconds=1))
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "difal-teste")])
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(inicio)
        .not_valid_after(fim)
        .sign(chave, hashes.SHA256())
    )
    arquivo = destino / "certificado.pfx"
    arquivo.write_bytes(
        serialization.pkcs12.serialize_key_and_certificates(
            name=b"difal-teste",
            key=chave,
            cert=certificado,
            cas=None,
            encryption_algorithm=serialization.BestAvailableEncryption(senha.encode()),
        )
    )
    return arquivo


def texto(elemento: etree._Element) -> str:
    return etree.tostring(elemento, encoding="unicode")

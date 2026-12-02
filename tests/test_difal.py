import pytest
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from python_difal_api import Difal, ErroCertificado, ErroValidacao, ErroSefaz, Guia
from python_difal_api.providers.dare_sp import DareSPProvider
from python_difal_api.providers.gnre import GnreProvider

CHAVE = "3" * 44
RESP_LOTE = "<ns:TRetLote_GNRE xmlns:ns='http://www.gnre.pe.gov.br'><ns:situacaoRecepcao><ns:codigo>100</ns:codigo></ns:situacaoRecepcao><ns:recibo><ns:numero>123</ns:numero></ns:recibo></ns:TRetLote_GNRE>"
RESP_OK = "<r xmlns='http://www.gnre.pe.gov.br'><situacaoProcess><codigo>402</codigo></situacaoProcess><linhaDigitavel>8368</linhaDigitavel><codigoBarras>8368000</codigoBarras><pdfGuias>UERG</pdfGuias></r>"
RESP_PROC = "<r xmlns='http://www.gnre.pe.gov.br'><situacaoProcess><codigo>400</codigo></situacaoProcess></r>"


class Svc:
    def __init__(self, resp):
        self.resp, self.enviado = resp, None

    def processar(self, xml):
        self.enviado = xml
        return self.resp

    consultar = processar


class Cli:
    def __init__(self, resp):
        self.service = Svc(resp)


@pytest.fixture
def pfx(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "teste")])
    agora = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(agora).not_valid_after(agora + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    p = tmp_path / "c.pfx"
    p.write_bytes(pkcs12.serialize_key_and_certificates(
        b"t", key, cert, None, serialization.BestAvailableEncryption(b"123")))
    return str(p)


def gnre(pfx, resp):
    cli = Cli(resp)
    d = Difal(pfx, "123", "homologacao", providers={})
    d._providers["GNRE"] = GnreProvider(d._certificado, "homologacao", clients={"lote": cli, "resultado": cli})
    return d, cli


def test_transmitir_gnre(pfx):
    d, cli = gnre(pfx, RESP_LOTE)
    g = d.transmitir("RJ", "10.5", CHAVE, "2026-12-10", "12345678000199")
    assert g == Guia(status="processando", protocolo="123")
    xml = cli.service.enviado
    assert xml.xpath("//*[local-name()='ufFavorecida']")[0].text == "RJ"
    assert xml.xpath("//*[local-name()='valorGNRE']")[0].text == "10.50"


def test_consultar_gnre(pfx):
    d, _ = gnre(pfx, RESP_OK)
    g = d.consultar("123", "RJ")
    assert g.status == "emitida" and g.linha_digitavel == "8368" and g.pdf_base64 == "UERG"
    d, _ = gnre(pfx, RESP_PROC)
    assert d.consultar("123", "MG").status == "processando"


def test_validacao(pfx):
    d, _ = gnre(pfx, RESP_LOTE)
    with pytest.raises(ErroValidacao):
        d.transmitir("RJ", 1, "123", "2026-12-10", "12345678000199")
    with pytest.raises(ErroValidacao):
        d.transmitir("R", 1, CHAVE, "2026-12-10", "12345678000199")


def test_erro_sefaz(pfx):
    d = Difal(pfx, "123")
    class Ruim:
        class service:
            @staticmethod
            def processar(x):
                raise RuntimeError("fora do ar")
    d._providers["GNRE"] = GnreProvider(d._certificado, "homologacao", clients={"lote": Ruim})
    with pytest.raises(ErroSefaz):
        d.transmitir("RJ", 1, CHAVE, "2026-12-10", "12345678000199")


def test_certificado(tmp_path, pfx, monkeypatch):
    monkeypatch.delenv("DIFAL_CERT_PATH", raising=False)
    with pytest.raises(ErroCertificado):
        Difal()
    with pytest.raises(ErroCertificado):
        Difal(pfx, "errada")
    monkeypatch.setenv("DIFAL_CERT_PATH", pfx)
    monkeypatch.setenv("DIFAL_CERT_PASSWORD", "123")
    assert Difal().ambiente == "homologacao"
    with pytest.raises(ErroValidacao):
        Difal(ambiente="x")


def test_roteamento(pfx):
    d = Difal(pfx, "123")
    assert type(d._provider("sp")).__name__ == "DareSPProvider"
    assert type(d._provider("ES")).__name__ == "DuaESProvider"
    assert type(d._provider("BA")).__name__ == "GnreProvider"


def test_dare_sp_mock(pfx):
    import httpx
    transp = httpx.MockTransport(lambda r: httpx.Response(200, json={"id": "9", "status": "emitida", "linhaDigitavel": "L"}))
    d = Difal(pfx, "123")
    d._providers["SP"] = DareSPProvider(d._certificado, "homologacao", httpx.Client(transport=transp))
    g = d.transmitir("SP", 5, CHAVE, "2026-12-10", "12345678000199")
    assert g.protocolo == "9" and g.linha_digitavel == "L"
    assert d.consultar("9", "SP").status == "emitida"

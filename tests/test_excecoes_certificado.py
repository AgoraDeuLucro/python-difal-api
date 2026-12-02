from datetime import datetime, timedelta, timezone

import pytest

from python_difal_api import DifalCredencialError, DifalValidacaoError
from python_difal_api.providers.gnre import GnreProvider

from apoio import SENHA, pfx


def test_pfx_invalido_nao_abre_rede(tmp_path):
    arquivo = tmp_path / "ruim.pfx"
    arquivo.write_bytes(b"nao-e-um-pfx")
    with pytest.raises(DifalCredencialError, match="inválido ou senha"):
        GnreProvider(str(arquivo), SENHA, "homologacao")


def test_senha_errada(certificado):
    with pytest.raises(DifalCredencialError, match="inválido ou senha"):
        GnreProvider(str(certificado), "senha-errada", "homologacao")


def test_certificado_vencido(tmp_path):
    arquivo = pfx(
        tmp_path,
        valido_ate=datetime.now(timezone.utc) - timedelta(days=1),
    )
    with pytest.raises(DifalCredencialError, match="fora da validade"):
        GnreProvider(str(arquivo), SENHA, "homologacao")


def test_caminho_ausente(monkeypatch):
    monkeypatch.delenv("DIFAL_CERT_PATH", raising=False)
    monkeypatch.delenv("DIFAL_CERT_SENHA", raising=False)
    with pytest.raises(DifalCredencialError, match="DIFAL_CERT_PATH"):
        GnreProvider()


def test_le_caminho_e_senha_do_ambiente(monkeypatch, certificado):
    monkeypatch.setenv("DIFAL_CERT_PATH", str(certificado))
    monkeypatch.setenv("DIFAL_CERT_SENHA", SENHA)
    provedor = GnreProvider()
    assert provedor.ambiente == "homologacao"
    assert provedor.session.verify is False


def test_producao_verifica_tls(certificado):
    provedor = GnreProvider(str(certificado), SENHA, "producao")
    assert provedor.session.verify is True


def test_ambiente_invalido(certificado):
    with pytest.raises(DifalValidacaoError, match="ambiente"):
        GnreProvider(str(certificado), SENHA, "sandbox")

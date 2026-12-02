import pytest
import requests
from zeep.exceptions import TransportError

from python_difal_api import DifalSefazError
from python_difal_api._base import DifalBase


def test_espera_dobra_e_trava_em_60():
    assert DifalBase._espera(1) == 2
    assert DifalBase._espera(2) == 4
    assert DifalBase._espera(5) == 32
    assert DifalBase._espera(6) == 60


def test_retry_em_erro_de_rede(provedor, monkeypatch):
    esperas = []
    monkeypatch.setattr("python_difal_api._base.sleep", lambda segundos: esperas.append(segundos))
    chamadas = {"n": 0}

    def operacao():
        chamadas["n"] += 1
        if chamadas["n"] < 3:
            raise TransportError("conexao recusada")
        return "ok"

    assert provedor.executar(operacao) == "ok"
    assert chamadas["n"] == 3
    assert esperas == [2, 4]


def test_http_500_esgota_e_vira_sefaz_error(provedor, monkeypatch):
    monkeypatch.setattr("python_difal_api._base.sleep", lambda _segundos: None)
    provedor.max_tentativas = 3

    def operacao():
        raise requests.HTTPError("HTTP 500")

    with pytest.raises(DifalSefazError, match="3 tentativas"):
        provedor.executar(operacao)


def test_http_4xx_nao_repete(provedor, monkeypatch):
    monkeypatch.setattr("python_difal_api._base.sleep", lambda _segundos: None)
    chamadas = {"n": 0}

    def operacao():
        chamadas["n"] += 1
        erro = TransportError("HTTP 400")
        erro.status_code = 400
        raise erro

    with pytest.raises(DifalSefazError, match="400"):
        provedor.executar(operacao)
    assert chamadas["n"] == 1

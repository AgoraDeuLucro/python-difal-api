import pytest

from python_difal_api import DifalValidacaoError
from python_difal_api.providers.dua_es import xml_emissao

from apoio import kwargs_transmissao


def test_sp_aguarda_documentacao_e_nao_monta_dua(difal, monkeypatch):
    def proibido(*_args, **_kwargs):
        raise AssertionError("o DUA-e não deveria ser montado")

    monkeypatch.setattr("python_difal_api.providers.gnre.xml_lote", proibido)
    monkeypatch.setattr("python_difal_api.providers.dua_es.xml_emissao", proibido)

    with pytest.raises(
        NotImplementedError,
        match="DARE-SP aguardando documentação oficial da SEFAZ-SP/Prodesp",
    ):
        difal.transmitir(**kwargs_transmissao(uf_destino="SP"))
    with pytest.raises(NotImplementedError, match="DARE-SP aguardando"):
        difal.consultar("1234567890", "SP")
    with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
        difal.consultar_regras_uf("SP", "100102")
    with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
        difal.consultar_regras_uf("ES", "100102")


def test_es_usa_o_provider_do_dua(difal, monkeypatch):
    chamadas = []

    def transmitir(dados):
        chamadas.append(("transmitir", dados.uf_destino))
        return "ok"

    def consultar(numero_recibo, uf_destino, cnpj=None):
        chamadas.append(("consultar", uf_destino, numero_recibo, cnpj))
        return "ok"

    monkeypatch.setattr(difal._dua_es, "transmitir", transmitir)
    monkeypatch.setattr(difal._dua_es, "consultar", consultar)
    monkeypatch.setattr(
        "python_difal_api.providers.gnre.xml_lote",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("GNRE")),
    )

    assert difal.transmitir(**kwargs_transmissao(uf_destino="es")) == "ok"
    assert difal.consultar("4005802591", "ES") == "ok"
    assert chamadas == [
        ("transmitir", "ES"),
        ("consultar", "ES", "4005802591", None),
    ]
    with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
        difal.consultar_regras_uf("ES", "100102")


def test_uf_e_recibo_invalidos(difal):
    with pytest.raises(DifalValidacaoError, match="uf_destino"):
        difal.transmitir(**kwargs_transmissao(uf_destino="ZZ"))
    with pytest.raises(DifalValidacaoError, match="numero_recibo"):
        difal.consultar("", "MG")


def test_xml_de_emissao_exige_area():
    from datetime import date
    from decimal import Decimal

    from python_difal_api.models import DadosGuia

    dados = DadosGuia(
        uf_destino="ES",
        valor=Decimal("10.00"),
        chave_nfe="35260612345678000199550010000000011234567890",
        vencimento=date(2026, 12, 15),
        cnpj_emitente="12345678000199",
        receita="100102",
        razao_social_emitente="Empresa Exemplo LTDA",
        uf_emitente="SP",
        municipio_emitente="57053",
        endereco_emitente="Rua Exemplo, 100",
    )
    with pytest.raises(DifalValidacaoError, match="cArea"):
        xml_emissao(dados, "2")

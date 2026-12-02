import pytest

from python_difal_api import DifalValidacaoError

from apoio import kwargs_transmissao


def test_sp_e_es_nao_chamam_a_gnre(difal, monkeypatch):
    def proibido(*_args, **_kwargs):
        raise AssertionError("a GNRE não deveria ser montada")

    monkeypatch.setattr("python_difal_api.providers.gnre.xml_lote", proibido)
    monkeypatch.setattr("python_difal_api.providers.gnre.xml_consulta_lote", proibido)

    for uf in ("SP", "es"):
        with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
            difal.transmitir(**kwargs_transmissao(uf_destino=uf))
        with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
            difal.consultar("1234567890", uf)
        with pytest.raises(NotImplementedError, match="UF ainda não suportada"):
            difal.consultar_regras_uf(uf, "100102")


def test_uf_e_recibo_invalidos(difal):
    with pytest.raises(DifalValidacaoError, match="uf_destino"):
        difal.transmitir(**kwargs_transmissao(uf_destino="ZZ"))
    with pytest.raises(DifalValidacaoError, match="numero_recibo"):
        difal.consultar("", "MG")

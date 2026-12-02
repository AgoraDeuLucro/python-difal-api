from datetime import date
from decimal import Decimal

from lxml import etree

from python_difal_api import CampoExtra
from python_difal_api.providers.gnre import xml_consulta_lote, xml_lote

from apoio import CHAVE, CNPJ, dados_guia, texto


def _local(elemento: etree._Element, nome: str) -> etree._Element:
    alvo = nome.lower()
    for nodo in elemento.iter():
        if etree.QName(nodo).localname.lower() == alvo:
            return nodo
    raise AssertionError(nome)


def test_lote_versao_receita_chave_e_valor():
    xml = xml_lote(dados_guia(), "2")
    corpo = texto(xml)
    assert xml.get("versao") == "2.00"
    assert _local(xml, "TDadosGNRE").get("versao") == "2.00"
    assert _local(xml, "ufFavorecida").text == "MG"
    assert _local(xml, "receita").text == "100102"
    assert _local(xml, "CNPJ").text == CNPJ
    documento = _local(xml, "documentoOrigem")
    assert documento.text == CHAVE
    assert documento.get("tipo") == "22"
    assert len(CHAVE) == 44
    valores = [
        nodo
        for nodo in xml.iter()
        if etree.QName(nodo).localname.lower() == "valor" and nodo.get("tipo")
    ]
    assert [(nodo.get("tipo"), nodo.text) for nodo in valores] == [
        ("11", "150.00"),
        ("21", "150.00"),
    ]
    assert _local(xml, "valorGNRE").text == "150.00"
    assert _local(xml, "mes").text == "12"
    assert _local(xml, "ano").text == "2026"
    assert "camposExtras" not in corpo


def test_fcp_usa_tipos_de_valor_do_fundo():
    xml = xml_lote(dados_guia(receita="100129", valor=Decimal("10.50")), "2")
    tipos = [
        nodo.get("tipo")
        for nodo in xml.iter()
        if etree.QName(nodo).localname.lower() == "valor" and nodo.get("tipo")
    ]
    assert tipos == ["12", "22"]


def test_campos_extras_entram_no_item():
    xml = xml_lote(
        dados_guia(
            campos_extras=(CampoExtra(codigo="36", valor=CHAVE, tipo="T"),),
            referencia=date(2026, 11, 1),
        ),
        "2",
    )
    extra = _local(xml, "campoExtra")
    assert _local(extra, "codigo").text == "36"
    assert _local(extra, "tipo").text == "T"
    assert _local(extra, "valor").text == CHAVE
    assert _local(xml, "mes").text == "11"


def test_consulta_do_recibo_pede_pdf_e_pagamento():
    xml = xml_consulta_lote("1234567890", "1")
    assert _local(xml, "ambiente").text == "1"
    assert _local(xml, "numeroRecibo").text == "1234567890"
    assert _local(xml, "incluirPDFGuias").text == "S"
    assert _local(xml, "incluirArquivoPagamento").text == "S"

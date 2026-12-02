import pytest
from lxml import etree

from python_difal_api import CampoExtra, DifalSefazError

from apoio import CHAVE, RespostaSoap, kwargs_transmissao, ler_fixture, texto


def _capturar(provedor, conteudo: bytes, status: int = 200):
    enviados = []

    def post_xml(url, envelope, headers):
        enviados.append((url, envelope, headers))
        return RespostaSoap(status, conteudo)

    provedor.transport.post_xml = post_xml
    return enviados


def _envelope(enviados) -> str:
    return texto(enviados[0][1])


def test_transmissao_envia_o_xml_e_devolve_o_recibo(difal):
    enviados = _capturar(difal._gnre, ler_fixture("gnre_lote_recebido.xml"))
    guia = difal.transmitir(
        **kwargs_transmissao(),
        campos_extras=[CampoExtra(codigo="36", valor="chave-extra", tipo="T")],
    )
    url, _envelope_el, headers = enviados[0]
    corpo = _envelope(enviados)
    assert url == "https://www.testegnre.pe.gov.br/gnreWS/services/GnreLoteRecepcao"
    assert "versaoDados>2.00" in corpo
    assert "100102" in corpo
    assert CHAVE in corpo
    assert "chave-extra" in corpo
    assert "campoExtra" in corpo
    assert 'action="http://www.gnre.pe.gov.br/webservice/GnreLoteRecepcao/processar"' in headers[
        "Content-Type"
    ]
    assert guia.status == "recebido"
    assert guia.numero_recibo == "1234567890"
    assert guia.protocolo == "1234567890"
    assert guia.mensagens == ["100: Lote recebido com sucesso"]


def test_rejeicao_de_negocio_volta_guia(difal):
    xml = b"""
    <TRetLote_GNRE xmlns="http://www.gnre.pe.gov.br">
      <situacaoRecepcao>
        <codigo>101</codigo>
        <descricao>Certificado invalido</descricao>
      </situacaoRecepcao>
    </TRetLote_GNRE>
    """
    _capturar(difal._gnre, xml)
    guia = difal.transmitir(**kwargs_transmissao())
    assert guia.status == "rejeitado"
    assert guia.numero_recibo is None
    assert guia.mensagens == ["101: Certificado invalido"]


def test_consulta_preenche_pagamento(difal):
    enviados = _capturar(difal._gnre, ler_fixture("gnre_resultado_emitido.xml"))
    guia = difal.consultar("1234567890", "MG")
    corpo = _envelope(enviados)
    assert enviados[0][0].endswith("/GnreResultadoLote")
    assert "1234567890" in corpo
    assert "incluirPDFGuias" in corpo
    assert guia.status == "emitida"
    assert guia.numero_recibo == "1234567890"
    assert guia.linha_digitavel.startswith("8581")
    assert guia.codigo_barras.startswith("8581")
    assert guia.pix_copia_cola == "00020126580014BR.GOV.BCB.PIX"
    assert guia.pdf_base64 == "JVBERi0xLjQ="


def test_lote_em_processamento(difal):
    xml = b"""
    <TResultLote_GNRE xmlns="http://www.gnre.pe.gov.br">
      <situacaoProcess>
        <codigo>401</codigo>
        <descricao>Lote em Processamento</descricao>
      </situacaoProcess>
    </TResultLote_GNRE>
    """
    _capturar(difal._gnre, xml)
    guia = difal.consultar("99", "rj")
    assert guia.status == "processando"
    assert guia.mensagens == ["401: Lote em Processamento"]


def test_guia_invalidada_e_rejeitada(difal):
    xml = """
    <TResultLote_GNRE xmlns="http://www.gnre.pe.gov.br">
      <situacaoProcess><codigo>402</codigo><descricao>Lote processado</descricao></situacaoProcess>
      <resultado>
        <guia>
          <situacaoGuia>1</situacaoGuia>
          <motivosRejeicao>
            <motivo>
              <codigo>216</codigo>
              <descricao>Documento de Origem nao informado</descricao>
              <campo>documentoOrigem</campo>
            </motivo>
          </motivosRejeicao>
        </guia>
      </resultado>
    </TResultLote_GNRE>
    """.encode()
    _capturar(difal._gnre, xml)
    guia = difal.consultar("99", "MG")
    assert guia.status == "rejeitado"
    assert "216: Documento de Origem nao informado (documentoOrigem)" in guia.mensagens


def test_config_uf(difal):
    enviados = _capturar(difal._gnre, ler_fixture("gnre_config_uf.xml"))
    regras = difal.consultar_regras_uf("mg", "100102")
    corpo = _envelope(enviados)
    assert enviados[0][0].endswith("/GnreConfigUF")
    assert ">MG<" in corpo or ">mg<" in corpo
    assert "100102" in corpo
    assert regras["uf"] == "MG"
    assert regras["situacao"]["codigo"] == "450"
    assert regras["receitas"][0]["codigo"] == "100102"
    assert regras["receitas"][0]["exige_documento_origem"] == "S"


def test_resposta_dentro_de_envelope_soap(difal):
    interno = ler_fixture("gnre_lote_recebido.xml")
    nodo = etree.fromstring(interno)
    envelope = (
        b'<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope">'
        b"<soap:Body><gnreRespostaMsg>"
        + etree.tostring(nodo)
        + b"</gnreRespostaMsg></soap:Body></soap:Envelope>"
    )
    _capturar(difal._gnre, envelope)
    guia = difal.transmitir(**kwargs_transmissao())
    assert guia.status == "recebido"
    assert guia.numero_recibo == "1234567890"


def test_fault_soap_nao_vira_guia(difal):
    fault = b"""
    <soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope">
      <soap:Body>
        <soap:Fault>
          <soap:Code><soap:Value>soap:Receiver</soap:Value></soap:Code>
          <soap:Reason><soap:Text>servico indisponivel</soap:Text></soap:Reason>
        </soap:Fault>
      </soap:Body>
    </soap:Envelope>
    """
    _capturar(difal._gnre, fault)
    with pytest.raises(DifalSefazError, match="servico indisponivel") as erro:
        difal.transmitir(**kwargs_transmissao())
    assert erro.value.codigo == "soap:Receiver"


def test_http_500_nao_trata_como_rejeicao_de_negocio(difal, monkeypatch):
    monkeypatch.setattr("python_difal_api._base.sleep", lambda _segundos: None)
    difal._gnre.max_tentativas = 2
    _capturar(difal._gnre, b"<erro/>", status=500)
    with pytest.raises(DifalSefazError, match="2 tentativas"):
        difal.transmitir(**kwargs_transmissao())

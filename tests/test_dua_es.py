import pytest
from lxml import etree

from python_difal_api import CampoExtra, DifalSefazError, DifalValidacaoError
from python_difal_api.providers.dare_sp import CODIGOS_DIFAL

from apoio import CHAVE, CNPJ, RespostaSoap, kwargs_transmissao, texto


def _dados_es(**extras):
    campos = extras.pop("campos_extras", [CampoExtra(codigo="cArea", valor="1902")])
    base = dict(uf_destino="ES", municipio_emitente="57053", campos_extras=campos)
    base.update(extras)
    return kwargs_transmissao(**base)


def _capturar(provedor, respostas: list[tuple[int, bytes]]):
    enviados = []
    fila = list(respostas)

    def post_xml(url, envelope, headers):
        enviados.append((url, envelope, headers))
        status, conteudo = fila.pop(0)
        return RespostaSoap(status, conteudo)

    provedor.transport.post_xml = post_xml
    return enviados


def _local(elemento, nome: str):
    alvo = nome.lower()
    for nodo in elemento.iter():
        if etree.QName(nodo).localname.lower() == alvo:
            return nodo
    raise AssertionError(nome)


def test_emissao_envia_xml_e_devolve_guia(difal):
    xml = b"""
    <retEmisDua xmlns="http://www.sefaz.es.gov.br/duae" versao="1.01">
      <tpAmb>2</tpAmb>
      <nProt>3f5dfa8c-13cf-4a2a-9600-182abc92b212</nProt>
      <cStat>105</cStat>
      <xMotivo>Dua emitido com sucesso</xMotivo>
      <dua>
        <nDua>4005802591</nDua>
        <nBar>85870000000601120007202730811400580425913100</nBar>
        <xPix>00020126580014BR.GOV.BCB.PIX</xPix>
      </dua>
    </retEmisDua>
    """
    enviados = _capturar(difal._dua_es, [(200, xml)])
    guia = difal.transmitir(**_dados_es())
    url, envelope, headers = enviados[0]
    corpo = texto(envelope)
    assert url == "https://homologacao.sefaz.es.gov.br/WsDua/DuaService.asmx"
    assert "duaEmissao" in headers["Content-Type"]
    assert _local(envelope, "versao").text == "1.01"
    assert _local(envelope, "cServ").text == "3867"
    assert _local(envelope, "cArea").text == "1902"
    assert _local(envelope, "cnpjPes").text == CNPJ
    assert _local(envelope, "xInf").text == CHAVE
    assert _local(envelope, "fPix").text == "true"
    assert _local(envelope, "cMun").text == "57053"
    assert "emisDua" in corpo
    assert guia.status == "emitida"
    assert guia.numero_recibo == "4005802591"
    assert guia.protocolo == "3f5dfa8c-13cf-4a2a-9600-182abc92b212"
    assert guia.codigo_barras.startswith("8587")
    assert guia.pix_copia_cola == "00020126580014BR.GOV.BCB.PIX"
    assert guia.linha_digitavel is None
    assert guia.mensagens == ["105: Dua emitido com sucesso"]


def test_rejeicao_de_negocio_volta_guia(difal):
    xml = b"""
    <retEmisDua xmlns="http://www.sefaz.es.gov.br/duae">
      <cStat>708</cStat>
      <xMotivo>CPF/CNPJ do cliente invalido</xMotivo>
    </retEmisDua>
    """
    _capturar(difal._dua_es, [(200, xml)])
    guia = difal.transmitir(**_dados_es())
    assert guia.status == "rejeitado"
    assert guia.mensagens == ["708: CPF/CNPJ do cliente invalido"]


def test_fcp_exige_cserv_e_area_e_municipio(difal):
    with pytest.raises(DifalValidacaoError, match="cArea"):
        difal.transmitir(**_dados_es(campos_extras=[]))
    with pytest.raises(DifalValidacaoError, match="5 dígitos"):
        difal.transmitir(**_dados_es(municipio_emitente="3550308"))
    with pytest.raises(DifalValidacaoError, match="cServ"):
        difal.transmitir(**_dados_es(receita="100129"))


def test_consulta_anexa_pdf(difal, monkeypatch):
    monkeypatch.setenv("DIFAL_ES_CNPJ_PESSOA", CNPJ)
    consulta = b"""
    <retConsDua xmlns="http://www.sefaz.es.gov.br/duae">
      <nProt>ee7d3b69-5a03-4a68-9fcb-083530bbe96e</nProt>
      <cStat>104</cStat>
      <xMotivo>Consulta Dua realizada com sucesso</xMotivo>
      <dua><nDUA>4005802591</nDUA><cBarra>85870000000601120007202730811400580425913100</cBarra></dua>
    </retConsDua>
    """
    pdf = b"""
    <retObterPdfDua xmlns="http://www.sefaz.es.gov.br/duae">
      <cStat>106</cStat>
      <xMotivo>PDF do Dua obtido com sucesso</xMotivo>
      <xPdf>JVBERi0xLjQ=</xPdf>
    </retObterPdfDua>
    """
    enviados = _capturar(difal._dua_es, [(200, consulta), (200, pdf)])
    guia = difal.consultar("4005802591", "ES")
    assert "duaConsulta" in enviados[0][2]["Content-Type"]
    assert "duaObterPdf" in enviados[1][2]["Content-Type"]
    assert _local(enviados[0][1], "cnpj").text == CNPJ
    assert guia.status == "emitida"
    assert guia.numero_recibo == "4005802591"
    assert guia.codigo_barras.startswith("8587")
    assert guia.pdf_base64 == "JVBERi0xLjQ="


def test_falha_do_pdf_nao_apaga_a_consulta(difal, monkeypatch):
    monkeypatch.setenv("DIFAL_ES_CNPJ_PESSOA", CNPJ)
    monkeypatch.setattr("python_difal_api._base.sleep", lambda _segundos: None)
    difal._dua_es.max_tentativas = 1
    consulta = b"""
    <retConsDua xmlns="http://www.sefaz.es.gov.br/duae">
      <cStat>104</cStat>
      <xMotivo>Consulta Dua realizada com sucesso</xMotivo>
      <nDua>4005802591</nDua>
    </retConsDua>
    """
    _capturar(difal._dua_es, [(200, consulta), (500, b"<erro/>")])
    guia = difal.consultar("99", "ES")
    assert guia.status == "emitida"
    assert guia.pdf_base64 is None
    assert any("500" in mensagem for mensagem in guia.mensagens)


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
    _capturar(difal._dua_es, [(200, fault)])
    with pytest.raises(DifalSefazError, match="servico indisponivel") as erro:
        difal.transmitir(**_dados_es())
    assert erro.value.codigo == "soap:Receiver"


def test_codigos_oficiais_do_dare_sp():
    assert CODIGOS_DIFAL["10101"]["receita"] == "101-6"
    assert CODIGOS_DIFAL["10201"]["receita"] == "102-8"
    assert CODIGOS_DIFAL["1030"]["receita"] == "103-0"
    assert CODIGOS_DIFAL["04602"]["receita"] == "046-2"

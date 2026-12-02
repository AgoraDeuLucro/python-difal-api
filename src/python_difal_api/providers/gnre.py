from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from lxml import etree

from ..exceptions import ErroSefaz, ErroValidacao
from ..models import Guia
from .base import Provider

NS = "http://www.gnre.pe.gov.br"
# TODO: confirmar URLs/WSDLs oficiais por ambiente no portal GNRE.
WSDLS = {
    "homologacao": {
        "config": "https://www.testegnre.pe.gov.br/gnreWS/services/GnreConfigUF?wsdl",
        "lote": "https://www.testegnre.pe.gov.br/gnreWS/services/GnreLoteRecepcao?wsdl",
        "resultado": "https://www.testegnre.pe.gov.br/gnreWS/services/GnreResultadoLote?wsdl",
    },
    "producao": {
        "config": "https://www.gnre.pe.gov.br/gnreWS/services/GnreConfigUF?wsdl",
        "lote": "https://www.gnre.pe.gov.br/gnreWS/services/GnreLoteRecepcao?wsdl",
        "resultado": "https://www.gnre.pe.gov.br/gnreWS/services/GnreResultadoLote?wsdl",
    },
}
# Código de receita do ICMS DIFAL (consumidor final não contribuinte), conforme GNRE.
RECEITA_DIFAL = "100099"
DOC_ORIGEM_NFE = "10"
VALOR_PRINCIPAL = "11"
SITUACAO_PROCESSADO = {"402"}  # lote processado com sucesso
SITUACOES_EM_PROCESSO = {"400", "401", "403"}  # recebido/em processamento


def _el(pai, tag, texto=None, **attrs):
    e = etree.SubElement(pai, f"{{{NS}}}{tag}", **attrs)
    if texto is not None:
        e.text = str(texto)
    return e


def _validar(uf_destino, valor, chave_nfe, vencimento, cnpj_emitente):
    if not re.fullmatch(r"[A-Za-z]{2}", uf_destino or ""):
        raise ErroValidacao("UF de destino inválida.")
    if not re.fullmatch(r"\d{44}", chave_nfe or ""):
        raise ErroValidacao("Chave da NF-e deve ter 44 dígitos.")
    if not re.fullmatch(r"\d{14}", cnpj_emitente or ""):
        raise ErroValidacao("CNPJ do emitente deve ter 14 dígitos (somente números).")
    try:
        valor = Decimal(str(valor))
    except InvalidOperation:
        raise ErroValidacao("Valor inválido.") from None
    if valor <= 0:
        raise ErroValidacao("Valor deve ser maior que zero.")
    if isinstance(vencimento, datetime):
        vencimento = vencimento.date()
    if isinstance(vencimento, str):
        try:
            vencimento = date.fromisoformat(vencimento)
        except ValueError:
            raise ErroValidacao("Vencimento deve estar no formato AAAA-MM-DD.") from None
    if not isinstance(vencimento, date):
        raise ErroValidacao("Vencimento inválido.")
    return valor, vencimento


class GnreProvider(Provider):
    """GNRE Nacional v2.00 (GnreConfigUF, GnreLoteRecepcao, GnreResultadoLote)."""

    def __init__(self, certificado, ambiente, clients: dict | None = None):
        super().__init__(certificado, ambiente)
        self._clients = clients or {}  # clientes zeep por serviço (injetáveis em testes)

    def _client(self, nome):
        if nome not in self._clients:
            from requests import Session
            from zeep import Client
            from zeep.transports import Transport

            sessao = Session()
            sessao.cert = self.certificado.exportar_pem()
            self._clients[nome] = Client(WSDLS[self.ambiente][nome], transport=Transport(session=sessao))
        return self._clients[nome]

    def _chamar(self, nome, operacao, xml: etree._Element):
        try:
            servico = self._client(nome).service
            return getattr(servico, operacao)(xml)
        except Exception as exc:
            raise ErroSefaz(f"Falha ao chamar GNRE ({nome}): {exc}") from exc

    @staticmethod
    def _parse(resposta) -> etree._Element:
        if isinstance(resposta, etree._Element):
            return resposta
        if isinstance(resposta, (bytes, str)):
            return etree.fromstring(resposta.encode() if isinstance(resposta, str) else resposta)
        raise ErroSefaz("Resposta GNRE em formato inesperado.")

    @staticmethod
    def _txt(raiz, caminho):
        achado = raiz.xpath(f".//*[local-name()='{caminho}']")
        return achado[0].text.strip() if achado and achado[0].text else None

    def montar_lote(self, uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras) -> etree._Element:
        valor, vencimento = _validar(uf_destino, valor, chave_nfe, vencimento, cnpj_emitente)
        lote = etree.Element(f"{{{NS}}}TLote_GNRE", versao="2.00", nsmap={None: NS})
        guias = _el(lote, "guias")
        g = _el(guias, "TDadosGNRE", versao="2.00")
        _el(g, "ufFavorecida", uf_destino.upper())
        _el(g, "tipoGnre", "0")
        emit = _el(g, "contribuinteEmitente")
        ident = _el(emit, "identificacao")
        _el(ident, "CNPJ", cnpj_emitente)
        for campo in ("razaoSocial", "endereco", "municipio", "uf", "cep", "telefone"):
            if extras.get(campo) is not None:
                _el(emit, campo, extras[campo])
        itens = _el(g, "itensGNRE")
        item = _el(itens, "item")
        _el(item, "receita", extras.get("receita", RECEITA_DIFAL))
        _el(item, "documentoOrigem", chave_nfe, tipo=DOC_ORIGEM_NFE)
        _el(item, "dataVencimento", vencimento.isoformat())
        _el(item, "valor", f"{valor:.2f}", tipo=VALOR_PRINCIPAL)
        _el(g, "valorGNRE", f"{valor:.2f}")
        _el(g, "dataPagamento", vencimento.isoformat())
        return lote

    def transmitir(self, uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras) -> Guia:
        lote = self.montar_lote(uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras)
        raiz = self._parse(self._chamar("lote", "processar", lote))
        codigo = self._txt(raiz, "codigo")
        recibo = self._txt(raiz, "numero")
        if codigo and codigo not in ("100", "105", "401"):
            desc = self._txt(raiz, "descricao") or "Lote rejeitado."
            return Guia(status="erro", mensagens_erro=[f"{codigo}: {desc}"])
        if not recibo:
            raise ErroSefaz("GNRE não retornou número de recibo do lote.")
        return Guia(status="processando", protocolo=recibo)

    def consultar(self, protocolo, uf_destino) -> Guia:
        if not protocolo:
            raise ErroValidacao("Protocolo obrigatório.")
        consulta = etree.Element(f"{{{NS}}}TConsLote_GNRE", nsmap={None: NS})
        _el(consulta, "ambiente", "1" if self.ambiente == "producao" else "2")
        _el(consulta, "numeroRecibo", protocolo)
        raiz = self._parse(self._chamar("resultado", "consultar", consulta))
        situacao = self._txt(raiz, "codigo")
        if situacao in SITUACOES_EM_PROCESSO:
            return Guia(status="processando", protocolo=protocolo)
        if situacao not in SITUACAO_PROCESSADO:
            desc = self._txt(raiz, "descricao") or "Falha no processamento."
            return Guia(status="erro", protocolo=protocolo, mensagens_erro=[f"{situacao}: {desc}"])
        motivos = [
            f"{self._txt(m, 'codigo')}: {self._txt(m, 'descricao')}"
            for m in raiz.xpath(".//*[local-name()='motivoRejeicao']")
        ]
        if motivos:
            return Guia(status="erro", protocolo=protocolo, mensagens_erro=motivos)
        return Guia(
            status="emitida",
            protocolo=protocolo,
            linha_digitavel=self._txt(raiz, "linhaDigitavel"),
            codigo_barras=self._txt(raiz, "codigoBarras"),
            pix=self._txt(raiz, "pix"),
            pdf_base64=self._txt(raiz, "pdfGuias"),
        )

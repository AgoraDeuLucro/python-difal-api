"""DUA-e da SEFAZ-ES, manual 1.01b. O XML deste serviço não é o da GNRE."""

from __future__ import annotations

import os

import requests
from lxml import etree

from .._base import DifalBase
from ..exceptions import DifalSefazError, DifalValidacaoError
from ..models import DadosGuia, Guia, somente_digitos, validar_uf

NS_DADOS = "http://www.sefaz.es.gov.br/duae"
NS_SOAP = "http://www.w3.org/2003/05/soap-envelope"
VERSAO = "1.01"
CNPJ_ORGAO_SEFAZ = "27080571000130"
CSERV_DIFAL = "3867"
_SUCESSO = {"104": "consulta", "105": "emissao", "106": "pdf"}
_URLS = {
    "homologacao": "https://homologacao.sefaz.es.gov.br/WsDua/DuaService.asmx",
    "producao": "https://app.sefaz.es.gov.br/WsDua/DuaService.asmx",
}
_OPERACOES = {
    "emissao": ("duaEmissao", "http://www.sefaz.es.gov.br/duae/wsdl/DuaEmissao"),
    "consulta": ("duaConsulta", "http://www.sefaz.es.gov.br/duae/wsdl/DuaConsulta"),
    "pdf": ("duaObterPdf", "http://www.sefaz.es.gov.br/duae/wsdl/DuaObterPdf"),
}


class DuaEsProvider(DifalBase):
    """Web Service SOAP do DUA-e. Uma chamada emite uma guia e uma receita."""

    def transmitir(self, dados: DadosGuia) -> Guia:
        validar_uf(dados.uf_destino, "uf_destino")
        elemento = xml_emissao(dados, self._codigo_ambiente())
        resposta = self._postar("emissao", elemento)
        return interpretar_dua(resposta, _xml(resposta))

    def consultar(self, numero_recibo: str, uf_destino: str) -> Guia:
        validar_uf(uf_destino, "uf_destino")
        recibo = somente_digitos(numero_recibo)
        if not recibo:
            raise DifalValidacaoError("numero_recibo é obrigatório")
        cnpj = self._cnpj_pessoa()
        resposta = self._postar(
            "consulta",
            xml_consulta(recibo, cnpj, self._codigo_ambiente()),
        )
        guia = interpretar_dua(resposta, _xml(resposta), numero_recibo=recibo)
        if guia.status != "emitida":
            return guia
        return self._anexar_pdf(guia, recibo, cnpj)

    def _anexar_pdf(self, guia: Guia, numero_recibo: str, cnpj: str) -> Guia:
        try:
            resposta = self._postar(
                "pdf",
                xml_pdf(numero_recibo, cnpj, self._codigo_ambiente()),
            )
        except DifalSefazError as exc:
            guia.mensagens.append(str(exc))
            return guia
        pdf = interpretar_dua(resposta, _xml(resposta), numero_recibo=numero_recibo)
        if pdf.pdf_base64:
            guia.pdf_base64 = pdf.pdf_base64
        else:
            guia.mensagens.extend(pdf.mensagens)
        return guia

    def _cnpj_pessoa(self) -> str:
        informado = os.environ.get("DIFAL_ES_CNPJ_PESSOA")
        if informado is not None and informado.strip():
            cnpj = somente_digitos(informado)
            if len(cnpj) != 14:
                raise DifalValidacaoError("DIFAL_ES_CNPJ_PESSOA deve ter 14 dígitos")
            return cnpj
        if self.cnpj_certificado:
            return self.cnpj_certificado
        raise DifalValidacaoError(
            "Informe DIFAL_ES_CNPJ_PESSOA ou use um certificado e-CNPJ com o CNPJ"
        )

    def _codigo_ambiente(self) -> str:
        return "1" if self.ambiente == "producao" else "2"

    def _postar(self, operacao: str, dados: etree._Element) -> etree._Element:
        metodo, namespace = _OPERACOES[operacao]
        envelope = envelope_soap(metodo, namespace, dados)
        headers = {
            "Content-Type": (
                f'application/soap+xml; charset=utf-8; action="{namespace}/{metodo}"'
            )
        }

        def chamar() -> etree._Element:
            response = self.transport.post_xml(_URLS[self.ambiente], envelope, headers)
            status = response.status_code
            if status >= 500:
                raise requests.HTTPError(f"HTTP {status}")
            if status >= 400:
                raise DifalSefazError(
                    f"HTTP {status} sem corpo de negócio",
                    codigo=str(status),
                )
            return elemento_negocio(response.content)

        return self.executar(chamar)


def xml_emissao(dados: DadosGuia, ambiente: str) -> etree._Element:
    municipio = somente_digitos(dados.municipio_emitente)
    if len(municipio) != 5:
        raise DifalValidacaoError("municipio_emitente do DUA-e deve ter 5 dígitos")
    referencia = dados.referencia or dados.vencimento
    extras = {campo.codigo: campo.valor.strip() for campo in dados.campos_extras}
    c_area = somente_digitos(extras.get("cArea", ""))
    if not c_area:
        raise DifalValidacaoError("DUA-e exige CampoExtra cArea")
    if dados.receita == "100102":
        c_serv = somente_digitos(extras.get("cServ", "")) or CSERV_DIFAL
    else:
        c_serv = somente_digitos(extras.get("cServ", ""))
        if not c_serv:
            raise DifalValidacaoError("receita 100129 exige CampoExtra cServ")
    cnpj_orgao = somente_digitos(extras.get("cnpjOrg", "")) or CNPJ_ORGAO_SEFAZ
    cnpj_emissor = somente_digitos(extras.get("cnpjEmi", "")) or dados.cnpj_emitente
    x_ide = (extras.get("xIde") or dados.cnpj_emitente)[:30]
    raiz = _tag("emisDua", attrib={"versao": VERSAO})
    _tag("tpAmb", raiz, ambiente)
    _tag("cnpjEmi", raiz, cnpj_emissor)
    _tag("cnpjOrg", raiz, cnpj_orgao)
    _tag("cArea", raiz, c_area)
    _tag("cServ", raiz, c_serv)
    _tag("cnpjPes", raiz, dados.cnpj_emitente)
    _tag("dRef", raiz, f"{referencia.year:04d}-{referencia.month:02d}")
    _tag("dVen", raiz, dados.vencimento.isoformat())
    _tag("dPag", raiz, dados.vencimento.isoformat())
    _tag("cMun", raiz, municipio)
    _tag("xInf", raiz, dados.chave_nfe)
    _tag("vRec", raiz, f"{dados.valor:.2f}")
    _tag("qtde", raiz, "1")
    _tag("xIde", raiz, x_ide)
    _tag("fPix", raiz, "true")
    return raiz


def xml_consulta(numero_recibo: str, cnpj: str, ambiente: str) -> etree._Element:
    raiz = _tag("consDua", attrib={"versao": VERSAO})
    _tag("tpAmb", raiz, ambiente)
    _tag("nDua", raiz, numero_recibo)
    _tag("cnpj", raiz, cnpj)
    return raiz


def xml_pdf(numero_recibo: str, cnpj: str, ambiente: str) -> etree._Element:
    raiz = _tag("obterPdfDua", attrib={"versao": VERSAO})
    _tag("tpAmb", raiz, ambiente)
    _tag("nDua", raiz, numero_recibo)
    _tag("cnpj", raiz, cnpj)
    return raiz


def envelope_soap(metodo: str, namespace: str, dados: etree._Element) -> etree._Element:
    envelope = etree.Element(
        f"{{{NS_SOAP}}}Envelope",
        nsmap={"soap": NS_SOAP},
    )
    cabecalho = etree.SubElement(envelope, f"{{{NS_SOAP}}}Header")
    controle = etree.SubElement(
        cabecalho,
        f"{{{namespace}}}duaServiceHeader",
        nsmap={None: namespace},
    )
    versao = etree.SubElement(controle, f"{{{namespace}}}versao")
    versao.text = VERSAO
    corpo = etree.SubElement(envelope, f"{{{NS_SOAP}}}Body")
    chamada = etree.SubElement(corpo, f"{{{namespace}}}{metodo}")
    chamada.append(dados)
    return envelope


def interpretar_dua(
    elemento: etree._Element,
    raw: str,
    numero_recibo: str | None = None,
) -> Guia:
    codigo = _texto(elemento, "cStat")
    motivo = _texto(elemento, "xMotivo")
    if not codigo:
        raise DifalSefazError("Resposta do DUA-e sem cStat")
    recibo = _primeiro_texto(elemento, "nDua", "nDUA") or numero_recibo
    return Guia(
        status="emitida" if codigo in _SUCESSO else "rejeitado",
        protocolo=_texto(elemento, "nProt") or None,
        numero_recibo=recibo,
        codigo_barras=_primeiro_texto(elemento, "nBar", "cBarra") or None,
        pix_copia_cola=_texto(elemento, "xPix") or None,
        pdf_base64=_texto(elemento, "xPdf") or None,
        mensagens=_mensagem(codigo, motivo),
        raw=raw,
    )


def elemento_negocio(conteudo: bytes) -> etree._Element:
    try:
        raiz = etree.fromstring(conteudo)
    except etree.XMLSyntaxError as exc:
        raise DifalSefazError("Resposta SOAP inválida") from exc
    falha = _fault(raiz)
    if falha is not None:
        codigo, mensagem = falha
        raise DifalSefazError(mensagem, codigo=codigo)
    for nodo in raiz.iter():
        if _nome(nodo) in {"retemisdua", "retconsdua", "retobterpdfdua", "emisdua"}:
            return nodo
    for nodo in raiz.iter():
        if _nome(nodo) == "cstat":
            return nodo.getparent()
    raise DifalSefazError("Resposta SOAP sem corpo de negócio do DUA-e")


def _tag(
    nome: str,
    pai: etree._Element | None = None,
    texto: str | None = None,
    attrib: dict | None = None,
) -> etree._Element:
    if pai is None:
        elemento = etree.Element(f"{{{NS_DADOS}}}{nome}", nsmap={None: NS_DADOS})
    else:
        elemento = etree.SubElement(pai, f"{{{NS_DADOS}}}{nome}")
    if attrib:
        for chave, valor in attrib.items():
            elemento.set(chave, valor)
    if texto is not None:
        elemento.text = texto
    return elemento


def _nome(elemento: etree._Element) -> str:
    return etree.QName(elemento).localname.lower()


def _filho(elemento: etree._Element | None, nome: str) -> etree._Element | None:
    if elemento is None:
        return None
    alvo = nome.lower()
    for nodo in elemento.iter():
        if _nome(nodo) == alvo:
            return nodo
    return None


def _texto(elemento: etree._Element | None, nome: str) -> str:
    nodo = _filho(elemento, nome)
    if nodo is None or nodo.text is None:
        return ""
    return nodo.text.strip()


def _primeiro_texto(elemento: etree._Element, *nomes: str) -> str:
    for nome in nomes:
        texto = _texto(elemento, nome)
        if texto:
            return texto
    return ""


def _mensagem(codigo: str, descricao: str) -> list[str]:
    if codigo and descricao:
        return [f"{codigo}: {descricao}"]
    return [codigo or descricao]


def _fault(raiz: etree._Element) -> tuple[str | None, str] | None:
    for nodo in raiz.iter():
        if _nome(nodo) != "fault":
            continue
        codigo = _texto(nodo, "faultcode") or _texto(nodo, "Value") or None
        mensagem = _texto(nodo, "faultstring") or _texto(nodo, "Text") or "Fault SOAP"
        return codigo, mensagem
    return None


def _xml(elemento: etree._Element) -> str:
    return etree.tostring(elemento, encoding="unicode")

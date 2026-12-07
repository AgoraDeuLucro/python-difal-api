"""GNRE Nacional 2.00. O XML deste serviço não é reaproveitado pelos outros."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import requests
from lxml import etree

from .._base import DifalBase
from ..exceptions import DifalSefazError, DifalValidacaoError
from ..models import RECEITAS_DIFAL, DadosGuia, Guia, somente_digitos, validar_uf

NS_DADOS = "http://www.gnre.pe.gov.br"
NS_SOAP = "http://www.w3.org/2003/05/soap-envelope"
VERSAO = "2.00"
TIPO_DOCUMENTO_NFE = "22"
_RAIZES = {"tretlote_gnre", "tresultlote_gnre", "tconfiguf"}
_PROCESSANDO = {"400", "401"}
_LOTE_CONCLUIDO = {"402", "403"}


@dataclass(frozen=True)
class _Servico:
    caminho: str
    namespace: str
    acao: str


_SERVICOS = {
    "config": _Servico(
        "/gnreWS/services/GnreConfigUF",
        "http://www.gnre.pe.gov.br/webservice/GnreConfigUF",
        "http://www.gnre.pe.gov.br/webservice/GnreConfigUF/consultar",
    ),
    "recepcao": _Servico(
        "/gnreWS/services/GnreLoteRecepcao",
        "http://www.gnre.pe.gov.br/webservice/GnreLoteRecepcao",
        "http://www.gnre.pe.gov.br/webservice/GnreLoteRecepcao/processar",
    ),
    "resultado": _Servico(
        "/gnreWS/services/GnreResultadoLote",
        "http://www.gnre.pe.gov.br/webservice/GnreResultadoLote",
        "http://www.gnre.pe.gov.br/webservice/GnreResultadoLote/consultar",
    ),
}
_HOSTS = {
    "producao": "https://www.gnre.pe.gov.br",
    "homologacao": "https://www.testegnre.pe.gov.br",
}


class GnreProvider(DifalBase):
    """Web Service SOAP da GNRE. Uma chamada envia uma guia e uma receita."""

    def consultar_regras_uf(self, uf: str, receita: str) -> dict:
        """
        Consulta a configuração da receita DIFAL na UF via GnreConfigUF.

        Args:
            uf (str): UF favorecida a consultar.
            receita (str): Código da receita (100102 ou 100129).

        Returns:
            dict: Configuração com ambiente, uf, situacao, receitas e raw.

        Raises:
            DifalValidacaoError: quando a UF ou a receita são inválidas.
            DifalSefazError: quando a resposta SOAP/HTTP falha sem corpo de negócio.

        Documentação: Manual GNRE Nacional 2.00.
        """
        uf_normalizada = validar_uf(uf, "uf")
        receita_normalizada = _receita(receita)
        elemento = xml_consulta_config(uf_normalizada, receita_normalizada, self._codigo_ambiente())
        resposta = self._postar("config", elemento)
        return interpretar_config(resposta, _xml(resposta))

    def transmitir(self, dados: DadosGuia) -> Guia:
        """
        Envia um lote GNRE 2.00 com uma guia e uma receita (GnreLoteRecepcao).

        Args:
            dados (DadosGuia): Dados já validados da guia a transmitir.

        Returns:
            Guia: Guia com status recebido (código 100 e recibo) ou rejeitado.

        Raises:
            DifalSefazError: quando a resposta SOAP/HTTP falha sem corpo de negócio.

        Documentação: Manual GNRE Nacional 2.00.
        """
        elemento = xml_lote(dados, self._codigo_ambiente())
        resposta = self._postar("recepcao", elemento)
        return interpretar_recepcao(resposta, _xml(resposta))

    def consultar(self, numero_recibo: str, uf_destino: str) -> Guia:
        """
        Consulta o resultado do lote GNRE pelo recibo (GnreResultadoLote).

        Args:
            numero_recibo (str): Número do recibo do lote.
            uf_destino (str): UF favorecida (validada; não entra no XML de consulta).

        Returns:
            Guia: Situação do lote/guia (emitida, processando ou rejeitado), com
                linha digitável, código de barras, PIX e PDF quando presentes.

        Raises:
            DifalValidacaoError: quando a UF é inválida ou o recibo está vazio.
            DifalSefazError: quando a resposta SOAP/HTTP falha sem corpo de negócio.

        Documentação: Manual GNRE Nacional 2.00.
        """
        validar_uf(uf_destino, "uf_destino")
        recibo = somente_digitos(numero_recibo)
        if not recibo:
            raise DifalValidacaoError("numero_recibo é obrigatório")
        elemento = xml_consulta_lote(recibo, self._codigo_ambiente())
        resposta = self._postar("resultado", elemento)
        return interpretar_resultado(resposta, _xml(resposta), numero_recibo=recibo)

    def _codigo_ambiente(self) -> str:
        return "1" if self.ambiente == "producao" else "2"

    def _postar(self, nome: str, dados: etree._Element) -> etree._Element:
        servico = _SERVICOS[nome]
        url = _HOSTS[self.ambiente] + servico.caminho
        envelope = envelope_soap(servico.namespace, dados)
        headers = {
            "Content-Type": (
                f'application/soap+xml; charset=utf-8; action="{servico.acao}"'
            )
        }

        def operacao() -> etree._Element:
            # zeep envia o envelope SOAP 1.2 com o certificado da sessão.
            response = self.transport.post_xml(url, envelope, headers)
            status = response.status_code
            if status >= 500:
                raise requests.HTTPError(f"HTTP {status}")
            if status >= 400:
                raise DifalSefazError(
                    f"HTTP {status} sem corpo de negócio",
                    codigo=str(status),
                )
            return elemento_negocio(response.content)

        return self.executar(operacao)


def xml_lote(dados: DadosGuia, _ambiente: str) -> etree._Element:
    """Monta o TLote_GNRE. O ambiente vai no host, não neste XML."""
    referencia = dados.referencia or dados.vencimento
    lote = _tag("TLote_GNRE", attrib={"versao": VERSAO})
    guias = _tag("guias", lote)
    guia = _tag("TDadosGNRE", guias, attrib={"versao": VERSAO})
    _tag("ufFavorecida", guia, dados.uf_destino)
    _tag("tipoGnre", guia, "0")
    emitente = _tag("contribuinteEmitente", guia)
    identificacao = _tag("identificacao", emitente)
    _tag("CNPJ", identificacao, dados.cnpj_emitente)
    _tag("razaoSocial", emitente, dados.razao_social_emitente)
    _tag("endereco", emitente, dados.endereco_emitente)
    _tag("municipio", emitente, dados.municipio_emitente)
    _tag("uf", emitente, dados.uf_emitente)
    if dados.cep_emitente:
        _tag("cep", emitente, dados.cep_emitente)
    itens = _tag("itensGNRE", guia)
    item = _tag("item", itens)
    _tag("receita", item, dados.receita)
    _tag(
        "documentoOrigem",
        item,
        dados.chave_nfe,
        attrib={"tipo": TIPO_DOCUMENTO_NFE},
    )
    ref = _tag("referencia", item)
    _tag("periodo", ref, "0")
    _tag("mes", ref, f"{referencia.month:02d}")
    _tag("ano", ref, str(referencia.year))
    _tag("dataVencimento", item, dados.vencimento.isoformat())
    for tipo_valor in _tipos_valor(dados.receita):
        _tag("valor", item, _decimal(dados.valor), attrib={"tipo": tipo_valor})
    if dados.campos_extras:
        extras = _tag("camposExtras", item)
        for campo in dados.campos_extras:
            nodo = _tag("campoExtra", extras)
            _tag("codigo", nodo, campo.codigo)
            if campo.tipo:
                _tag("tipo", nodo, campo.tipo)
            _tag("valor", nodo, campo.valor)
    _tag("valorGNRE", guia, _decimal(dados.valor))
    _tag("dataPagamento", guia, dados.vencimento.isoformat())
    return lote


def xml_consulta_lote(numero_recibo: str, ambiente: str) -> etree._Element:
    raiz = _tag("TConsLote_GNRE")
    _tag("ambiente", raiz, ambiente)
    _tag("numeroRecibo", raiz, numero_recibo)
    _tag("incluirPDFGuias", raiz, "S")
    _tag("incluirArquivoPagamento", raiz, "S")
    return raiz


def xml_consulta_config(uf: str, receita: str, ambiente: str) -> etree._Element:
    raiz = _tag("TConsultaConfigUf")
    _tag("ambiente", raiz, ambiente)
    _tag("uf", raiz, uf)
    _tag("receita", raiz, receita)
    return raiz


def envelope_soap(namespace: str, dados: etree._Element) -> etree._Element:
    envelope = etree.Element(
        f"{{{NS_SOAP}}}Envelope",
        nsmap={"soap": NS_SOAP, "gnre": namespace},
    )
    cabecalho = etree.SubElement(envelope, f"{{{NS_SOAP}}}Header")
    mensagem = etree.SubElement(cabecalho, f"{{{namespace}}}gnreCabecMsg")
    versao = etree.SubElement(mensagem, f"{{{namespace}}}versaoDados")
    versao.text = VERSAO
    corpo = etree.SubElement(envelope, f"{{{NS_SOAP}}}Body")
    dados_msg = etree.SubElement(corpo, f"{{{namespace}}}gnreDadosMsg")
    dados_msg.append(dados)
    return envelope


def interpretar_recepcao(elemento: etree._Element, raw: str) -> Guia:
    codigo = _texto_caminho(elemento, "situacaoRecepcao", "codigo")
    descricao = _texto_caminho(elemento, "situacaoRecepcao", "descricao")
    recibo = _texto_caminho(elemento, "recibo", "numero")
    mensagens = _mensagem(codigo, descricao)
    if codigo == "100" and recibo:
        return Guia(
            status="recebido",
            protocolo=recibo,
            numero_recibo=recibo,
            mensagens=mensagens,
            raw=raw,
        )
    return Guia(status="rejeitado", mensagens=mensagens, raw=raw)


def interpretar_resultado(
    elemento: etree._Element,
    raw: str,
    numero_recibo: str | None = None,
) -> Guia:
    codigo = _texto_caminho(elemento, "situacaoProcess", "codigo")
    descricao = _texto_caminho(elemento, "situacaoProcess", "descricao")
    guia_xml = _filho_profundo(elemento, "guia")
    situacao_guia = _texto(guia_xml, "situacaoGuia") if guia_xml is not None else ""
    motivos = _motivos(guia_xml)
    status = _status_resultado(codigo, situacao_guia, bool(motivos))
    mensagens = _mensagem(codigo, descricao) + motivos
    if guia_xml is not None and situacao_guia:
        mensagens.append(f"situacaoGuia {situacao_guia}")
    linha = ""
    barras = ""
    pix = ""
    if guia_xml is not None:
        linha = _texto(guia_xml, "linhaDigitavel") or _texto(guia_xml, "representacaoNumerica")
        barras = _texto(guia_xml, "codigoBarras")
        pix = _texto(guia_xml, "qrcodePayload")
    pdf = _texto_caminho(elemento, "resultado", "pdfGuias") or _texto(elemento, "pdfGuias")
    return Guia(
        status=status,
        protocolo=numero_recibo,
        numero_recibo=numero_recibo,
        linha_digitavel=linha or None,
        codigo_barras=barras or None,
        pix_copia_cola=pix or None,
        pdf_base64=pdf or None,
        mensagens=mensagens,
        raw=raw,
    )


def interpretar_config(elemento: etree._Element, raw: str) -> dict:
    receitas = []
    bloco = _filho(elemento, "receitas")
    if bloco is not None:
        for receita in _filhos(bloco, "receita"):
            receitas.append(
                {
                    "codigo": receita.get("codigo") or _texto(receita, "codigo"),
                    "descricao": _texto(receita, "descricao"),
                    "exige_detalhamento_receita": _texto(receita, "exigeDetalhamentoReceita"),
                    "exige_documento_origem": _texto(receita, "exigeDocumentoOrigem"),
                }
            )
    return {
        "ambiente": _texto(elemento, "ambiente"),
        "uf": _texto(elemento, "uf"),
        "situacao": {
            "codigo": _texto_caminho(elemento, "situacaoConsulta", "codigo"),
            "descricao": _texto_caminho(elemento, "situacaoConsulta", "descricao"),
        },
        "receitas": receitas,
        "raw": raw,
    }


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
        if _nome(nodo) in _RAIZES:
            return nodo
    raise DifalSefazError("Resposta SOAP sem corpo de negócio da GNRE")


def _status_resultado(codigo_lote: str, situacao_guia: str, tem_motivo: bool) -> str:
    if situacao_guia in {"1", "2", "3"} or (tem_motivo and situacao_guia != "0"):
        return "rejeitado"
    if situacao_guia == "4" or codigo_lote in _PROCESSANDO:
        return "processando"
    if codigo_lote == "403" and situacao_guia == "":
        return "processando"
    if codigo_lote in _LOTE_CONCLUIDO and situacao_guia in {"", "0"}:
        return "emitida"
    return "rejeitado"


def _tipos_valor(receita: str) -> tuple[str, str]:
    if receita == "100129":
        return ("12", "22")
    return ("11", "21")


def _receita(valor: str) -> str:
    receita = somente_digitos(valor)
    if receita not in RECEITAS_DIFAL:
        raise DifalValidacaoError(
            "receita deve ser 100102 (partilha) ou 100129 (FCP)"
        )
    return receita


def _decimal(valor: Decimal) -> str:
    return f"{valor:.2f}"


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
    for nodo in elemento:
        if _nome(nodo) == alvo:
            return nodo
    return None


def _filhos(elemento: etree._Element, nome: str) -> list[etree._Element]:
    alvo = nome.lower()
    return [nodo for nodo in elemento if _nome(nodo) == alvo]


def _filho_profundo(elemento: etree._Element | None, nome: str) -> etree._Element | None:
    if elemento is None:
        return None
    alvo = nome.lower()
    for nodo in elemento.iter():
        if nodo is not elemento and _nome(nodo) == alvo:
            return nodo
    return None


def _texto(elemento: etree._Element | None, nome: str) -> str:
    nodo = _filho(elemento, nome)
    if nodo is None or nodo.text is None:
        return ""
    return nodo.text.strip()


def _texto_caminho(elemento: etree._Element, pai: str, filho: str) -> str:
    bloco = _filho(elemento, pai)
    if bloco is None:
        bloco = _filho_profundo(elemento, pai)
    return _texto(bloco, filho)


def _mensagem(codigo: str, descricao: str) -> list[str]:
    if codigo and descricao:
        return [f"{codigo}: {descricao}"]
    if codigo or descricao:
        return [codigo or descricao]
    return []


def _motivos(guia: etree._Element | None) -> list[str]:
    if guia is None:
        return []
    bloco = _filho(guia, "motivosRejeicao")
    if bloco is None:
        return []
    motivos = []
    for motivo in _filhos(bloco, "motivo"):
        codigo = _texto(motivo, "codigo")
        descricao = _texto(motivo, "descricao") or _texto(motivo, "descrição")
        campo = _texto(motivo, "campo")
        texto = ": ".join(parte for parte in (codigo, descricao) if parte)
        if campo:
            texto = f"{texto} ({campo})" if texto else campo
        if texto:
            motivos.append(texto)
    return motivos


def _fault(raiz: etree._Element) -> tuple[str | None, str] | None:
    for nodo in raiz.iter():
        if _nome(nodo) != "fault":
            continue
        codigo = _texto(nodo, "faultcode") or _texto_caminho(nodo, "Code", "Value") or None
        mensagem = (
            _texto(nodo, "faultstring")
            or _texto_caminho(nodo, "Reason", "Text")
            or "Fault SOAP"
        )
        return codigo, mensagem
    return None


def _xml(elemento: etree._Element) -> str:
    return etree.tostring(elemento, encoding="unicode")

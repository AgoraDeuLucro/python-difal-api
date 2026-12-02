"""Fachada usada pelo backend. O roteamento por UF fica escondido aqui."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Sequence

from .exceptions import DifalValidacaoError
from .models import CampoExtra, Guia, montar_dados_guia, somente_digitos, validar_uf
from .providers.dare_sp import DareSpProvider
from .providers.dua_es import DuaEsProvider
from .providers.gnre import GnreProvider

_MENSAGEM_UF = "UF ainda não suportada"


class Difal:
    def __init__(
        self,
        certificado: str | None = None,
        senha: str | None = None,
        ambiente: str = "homologacao",
    ) -> None:
        argumentos = {
            "certificado": certificado,
            "senha": senha,
            "ambiente": ambiente,
        }
        self._gnre = GnreProvider(**argumentos)
        self._dare_sp = DareSpProvider(**argumentos)
        self._dua_es = DuaEsProvider(**argumentos)

    def transmitir(
        self,
        uf_destino: str,
        valor: Decimal | str,
        chave_nfe: str,
        vencimento: date | str,
        cnpj_emitente: str,
        *,
        receita: str = "100102",
        razao_social_emitente: str,
        uf_emitente: str,
        municipio_emitente: str,
        endereco_emitente: str,
        cep_emitente: str | None = None,
        referencia: date | str | None = None,
        campos_extras: Sequence[CampoExtra] | None = None,
    ) -> Guia:
        dados = montar_dados_guia(
            uf_destino,
            valor,
            chave_nfe,
            vencimento,
            cnpj_emitente,
            receita=receita,
            razao_social_emitente=razao_social_emitente,
            uf_emitente=uf_emitente,
            municipio_emitente=municipio_emitente,
            endereco_emitente=endereco_emitente,
            cep_emitente=cep_emitente,
            referencia=referencia,
            campos_extras=campos_extras,
        )
        return self._provedor(dados.uf_destino).transmitir(dados)

    def consultar(
        self,
        numero_recibo: str,
        uf_destino: str,
        cnpj: str | None = None,
    ) -> Guia:
        uf = validar_uf(uf_destino, "uf_destino")
        recibo = somente_digitos(numero_recibo)
        if not recibo:
            raise DifalValidacaoError("numero_recibo é obrigatório")
        if cnpj is not None and cnpj.strip() and uf != "ES":
            raise DifalValidacaoError("cnpj só é usado na consulta do DUA-e")
        if uf == "ES":
            return self._dua_es.consultar(recibo, uf, cnpj)
        return self._provedor(uf).consultar(recibo, uf)

    def consultar_regras_uf(self, uf: str, receita: str) -> dict:
        destino = validar_uf(uf, "uf")
        if destino in {"SP", "ES"}:
            raise NotImplementedError(_MENSAGEM_UF)
        return self._gnre.consultar_regras_uf(destino, receita)

    def _provedor(self, uf: str) -> GnreProvider | DareSpProvider | DuaEsProvider:
        if uf == "SP":
            return self._dare_sp
        if uf == "ES":
            return self._dua_es
        return self._gnre

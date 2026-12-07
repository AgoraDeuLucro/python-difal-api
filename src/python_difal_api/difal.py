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
        """
        Transmite uma guia de DIFAL para a UF de destino.

        Monta os dados da guia, escolhe o provedor (GNRE, DUA-e ou DARE-SP)
        conforme a UF e devolve a Guia retornada pelo serviço.

        Args:
            uf_destino (str): UF favorecida da guia.
            valor (Decimal | str): Valor do DIFAL.
            chave_nfe (str): Chave da NF-e com 44 dígitos.
            vencimento (date | str): Data de vencimento da guia.
            cnpj_emitente (str): CNPJ do emitente com 14 dígitos.
            receita (str): Código da receita (100102 ou 100129). Padrão: 100102.
            razao_social_emitente (str): Razão social do emitente.
            uf_emitente (str): UF do emitente.
            municipio_emitente (str): Código do município do emitente.
            endereco_emitente (str): Endereço do emitente.
            cep_emitente (str, optional): CEP com 8 dígitos, se informado.
            referencia (date | str, optional): Mês/ano de referência; se omitido, usa o vencimento.
            campos_extras (Sequence[CampoExtra], optional): Campos extras exigidos pela UF.

        Returns:
            Guia: Resultado da transmissão (status, recibo, mensagens e raw).

        Raises:
            DifalValidacaoError: quando algum campo de entrada é inválido.
            DifalSefazError: quando a chamada SOAP/HTTP falha sem corpo de negócio.
            NotImplementedError: quando a UF de destino é SP (DARE-SP ainda não implementado).
            DifalCredencialError: quando o certificado e-CNPJ não pode ser carregado.

        Documentação: Manual GNRE Nacional 2.00 (demais UFs), Manual DUA-e 1.01b (ES);
        DARE-SP sem manual oficial publicado.
        """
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
        """
        Consulta o resultado de uma guia pelo número do recibo.

        Args:
            numero_recibo (str): Número do recibo retornado na transmissão.
            uf_destino (str): UF usada na transmissão (define o provedor).
            cnpj (str, optional): CNPJ da pessoa na consulta do DUA-e; só é aceito para ES.

        Returns:
            Guia: Situação atual da guia (status, linha digitável, PIX, PDF quando houver).

        Raises:
            DifalValidacaoError: quando a UF é inválida, o recibo está vazio ou cnpj
                é informado fora do Espírito Santo.
            DifalSefazError: quando a chamada SOAP/HTTP falha sem corpo de negócio.
            NotImplementedError: quando a UF de destino é SP (DARE-SP ainda não implementado).
            DifalCredencialError: quando o certificado e-CNPJ não pode ser carregado.

        Documentação: Manual GNRE Nacional 2.00 (demais UFs), Manual DUA-e 1.01b (ES);
        DARE-SP sem manual oficial publicado.
        """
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
        """
        Consulta as regras da receita DIFAL na GNRE para a UF informada.

        Args:
            uf (str): UF favorecida a consultar.
            receita (str): Código da receita (100102 ou 100129).

        Returns:
            dict: Configuração com ambiente, uf, situacao, receitas e raw.

        Raises:
            DifalValidacaoError: quando a UF ou a receita são inválidas.
            NotImplementedError: quando a UF é SP ou ES (ainda não suportadas nesta consulta).
            DifalSefazError: quando a chamada SOAP/HTTP da GNRE falha sem corpo de negócio.
            DifalCredencialError: quando o certificado e-CNPJ não pode ser carregado.

        Documentação: Manual GNRE Nacional 2.00.
        """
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

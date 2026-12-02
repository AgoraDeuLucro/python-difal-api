"""Modelo único devolvido por todos os provedores."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence

from .exceptions import DifalValidacaoError

UFS = frozenset(
    {
        "AC",
        "AL",
        "AM",
        "AP",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MG",
        "MS",
        "MT",
        "PA",
        "PB",
        "PE",
        "PI",
        "PR",
        "RJ",
        "RN",
        "RO",
        "RR",
        "RS",
        "SC",
        "SE",
        "SP",
        "TO",
    }
)
RECEITAS_DIFAL = frozenset({"100102", "100129"})
TIPOS_CAMPO_EXTRA = frozenset({"T", "N", "D"})


@dataclass(frozen=True)
class CampoExtra:
    codigo: str
    valor: str
    tipo: str | None = None


@dataclass
class Guia:
    status: str
    protocolo: str | None = None
    numero_recibo: str | None = None
    linha_digitavel: str | None = None
    codigo_barras: str | None = None
    pix_copia_cola: str | None = None
    pdf_base64: str | None = None
    mensagens: list[str] = field(default_factory=list)
    raw: Any = None


@dataclass(frozen=True)
class DadosGuia:
    uf_destino: str
    valor: Decimal
    chave_nfe: str
    vencimento: date
    cnpj_emitente: str
    receita: str
    razao_social_emitente: str
    uf_emitente: str
    municipio_emitente: str
    endereco_emitente: str
    cep_emitente: str | None = None
    referencia: date | None = None
    campos_extras: tuple[CampoExtra, ...] = ()


def somente_digitos(valor: object) -> str:
    return "".join(caractere for caractere in str(valor) if caractere.isdigit())


def validar_uf(valor: object, campo: str) -> str:
    uf = str(valor or "").strip().upper()
    if uf not in UFS:
        raise DifalValidacaoError(f"{campo} inválida: {valor!r}")
    return uf


def montar_dados_guia(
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
) -> DadosGuia:
    dados = DadosGuia(
        uf_destino=validar_uf(uf_destino, "uf_destino"),
        valor=_valor(valor),
        chave_nfe=_chave(chave_nfe),
        vencimento=_data(vencimento, "vencimento"),
        cnpj_emitente=_cnpj(cnpj_emitente),
        receita=_receita(receita),
        razao_social_emitente=_texto(razao_social_emitente, "razao_social_emitente", 60),
        uf_emitente=validar_uf(uf_emitente, "uf_emitente"),
        municipio_emitente=_municipio(municipio_emitente),
        endereco_emitente=_texto(endereco_emitente, "endereco_emitente", 60),
        cep_emitente=_cep(cep_emitente),
        referencia=_data(referencia, "referencia") if referencia else None,
        campos_extras=_campos_extras(campos_extras),
    )
    return dados


def _valor(valor: Decimal | str) -> Decimal:
    texto = str(valor).strip()
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")
    try:
        quantizado = Decimal(texto).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise DifalValidacaoError(f"valor inválido: {valor!r}") from exc
    if quantizado <= 0 or quantizado > Decimal("999999999.99"):
        raise DifalValidacaoError(f"valor fora do intervalo: {quantizado}")
    return quantizado


def _chave(valor: str) -> str:
    chave = somente_digitos(valor)
    if len(chave) != 44:
        raise DifalValidacaoError("chave_nfe deve ter 44 dígitos")
    return chave


def _cnpj(valor: str) -> str:
    cnpj = somente_digitos(valor)
    if len(cnpj) != 14:
        raise DifalValidacaoError("cnpj_emitente deve ter 14 dígitos")
    return cnpj


def _receita(valor: str) -> str:
    receita = somente_digitos(valor)
    if receita not in RECEITAS_DIFAL:
        raise DifalValidacaoError(
            "receita deve ser 100102 (partilha) ou 100129 (FCP)"
        )
    return receita


def _texto(valor: str, campo: str, limite: int) -> str:
    texto = str(valor or "").strip()
    if not texto:
        raise DifalValidacaoError(f"{campo} é obrigatório")
    if len(texto) > limite:
        raise DifalValidacaoError(f"{campo} deve ter no máximo {limite} caracteres")
    return texto


def _municipio(valor: str) -> str:
    codigo = somente_digitos(valor)
    if not codigo:
        raise DifalValidacaoError("municipio_emitente é obrigatório")
    return codigo


def _cep(valor: str | None) -> str | None:
    if valor is None or str(valor).strip() == "":
        return None
    cep = somente_digitos(valor)
    if len(cep) != 8:
        raise DifalValidacaoError("cep_emitente deve ter 8 dígitos")
    return cep


def _data(valor: date | datetime | str, campo: str) -> date:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    try:
        return date.fromisoformat(texto[:10])
    except ValueError as exc:
        raise DifalValidacaoError(
            f"{campo} deve estar no formato AAAA-MM-DD"
        ) from exc


def _campos_extras(valores: Sequence[CampoExtra] | None) -> tuple[CampoExtra, ...]:
    if not valores:
        return ()
    extras: list[CampoExtra] = []
    for item in valores:
        if not isinstance(item, CampoExtra):
            raise DifalValidacaoError(
                "campos_extras deve ser uma sequência de CampoExtra"
            )
        codigo = str(item.codigo or "").strip()
        valor = str(item.valor or "").strip()
        if not codigo or not valor:
            raise DifalValidacaoError("CampoExtra exige codigo e valor")
        tipo = str(item.tipo).strip().upper() if item.tipo else None
        if tipo and tipo not in TIPOS_CAMPO_EXTRA:
            raise DifalValidacaoError("tipo do CampoExtra deve ser T, N ou D")
        extras.append(CampoExtra(codigo=codigo, valor=valor, tipo=tipo))
    return tuple(extras)

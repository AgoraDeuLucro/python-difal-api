from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Guia:
    status: str  # "processando", "emitida" ou "erro"
    protocolo: str | None = None
    linha_digitavel: str | None = None
    codigo_barras: str | None = None
    pix: str | None = None
    pdf_base64: str | None = None
    mensagens_erro: list[str] = field(default_factory=list)

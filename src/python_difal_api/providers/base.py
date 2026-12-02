from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Guia


class Provider(ABC):
    def __init__(self, certificado, ambiente: str):
        self.certificado = certificado
        self.ambiente = ambiente

    @abstractmethod
    def transmitir(self, uf_destino: str, valor, chave_nfe: str, vencimento, cnpj_emitente: str, **extras) -> Guia:
        ...

    @abstractmethod
    def consultar(self, protocolo: str, uf_destino: str) -> Guia:
        ...

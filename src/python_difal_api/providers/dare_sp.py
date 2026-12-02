"""DARE de São Paulo. A chamada ao serviço ainda não está implementada."""

from .._base import DifalBase
from ..models import DadosGuia, Guia


class DareSpProvider(DifalBase):
    def transmitir(self, dados: DadosGuia) -> Guia:
        raise NotImplementedError("UF ainda não suportada")

    def consultar(self, numero_recibo: str, uf_destino: str) -> Guia:
        raise NotImplementedError("UF ainda não suportada")

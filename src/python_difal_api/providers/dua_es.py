from __future__ import annotations

from ..models import Guia
from .base import Provider

# TODO: confirmar WSDLs oficiais do Web Service DUA-e (SEFAZ-ES).
WSDLS = {
    "homologacao": "https://TODO-homologacao.sefaz.es.gov.br/duae?wsdl",
    "producao": "https://TODO-producao.sefaz.es.gov.br/duae?wsdl",
}


class DuaESProvider(Provider):
    def __init__(self, certificado, ambiente, client=None):
        super().__init__(certificado, ambiente)
        self._client = client  # cliente zeep (injetável em testes)

    def transmitir(self, uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras) -> Guia:
        # TODO: montar envelope SOAP do DUA-e e chamar o serviço de emissão (zeep).
        raise NotImplementedError("DUA-e (ES) ainda não implementado: falta documentação.")

    def consultar(self, protocolo, uf_destino) -> Guia:
        # TODO: implementar consulta do DUA-e.
        raise NotImplementedError("DUA-e (ES) ainda não implementado: falta documentação.")

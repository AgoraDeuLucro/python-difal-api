from __future__ import annotations

import httpx

from ..exceptions import ErroSefaz
from ..models import Guia
from .base import Provider

# TODO: confirmar URLs oficiais da API REST SEFAZ-DARE em cada ambiente.
URLS = {
    "homologacao": "https://TODO-homologacao.fazenda.sp.gov.br/dare",
    "producao": "https://TODO-producao.fazenda.sp.gov.br/dare",
}


class DareSPProvider(Provider):
    def __init__(self, certificado, ambiente, http_client: httpx.Client | None = None):
        super().__init__(certificado, ambiente)
        self._http = http_client

    def _client(self) -> httpx.Client:
        if self._http is None:
            self._http = httpx.Client(cert=self.certificado.exportar_pem(), timeout=30)
        return self._http

    def _request(self, metodo, caminho, **kw) -> dict:
        try:
            resp = self._client().request(metodo, URLS[self.ambiente] + caminho, **kw)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise ErroSefaz(f"Falha na API DARE-SP: {exc}") from exc

    def transmitir(self, uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras) -> Guia:
        # TODO: mapear o payload conforme documentação da SEFAZ-DARE.
        payload = {
            "valor": str(valor),
            "chaveNfe": chave_nfe,
            "vencimento": str(vencimento),
            "cnpjEmitente": cnpj_emitente,
            **extras,
        }
        return self._para_guia(self._request("POST", "/guias", json=payload))

    def consultar(self, protocolo, uf_destino) -> Guia:
        return self._para_guia(self._request("GET", f"/guias/{protocolo}"))

    @staticmethod
    def _para_guia(dados: dict) -> Guia:
        # TODO: ajustar nomes dos campos à resposta real.
        erros = dados.get("erros") or []
        return Guia(
            status="erro" if erros else dados.get("status", "processando"),
            protocolo=dados.get("id") or dados.get("protocolo"),
            linha_digitavel=dados.get("linhaDigitavel"),
            codigo_barras=dados.get("codigoBarras"),
            pix=dados.get("pix"),
            pdf_base64=dados.get("pdf"),
            mensagens_erro=[str(e) for e in erros],
        )

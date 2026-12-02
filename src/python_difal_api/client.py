from __future__ import annotations

from .config import Certificado, resolver_ambiente
from .exceptions import ErroValidacao
from .models import Guia
from .providers.base import Provider
from .providers.dare_sp import DareSPProvider
from .providers.dua_es import DuaESProvider
from .providers.gnre import GnreProvider


class Difal:
    """Interface única: roteia pela UF de destino (SP=DARE, ES=DUA-e, demais=GNRE)."""

    def __init__(self, certificado: str | None = None, senha: str | None = None,
                 ambiente: str | None = None, *, providers: dict[str, Provider] | None = None):
        self.ambiente = resolver_ambiente(ambiente)
        self._certificado = Certificado.carregar(certificado, senha)
        self._providers: dict[str, Provider] = dict(providers or {})

    def _provider(self, uf: str) -> Provider:
        if not isinstance(uf, str) or len(uf) != 2 or not uf.isalpha():
            raise ErroValidacao("UF de destino inválida.")
        uf = uf.upper()
        chave = uf if uf in ("SP", "ES") else "GNRE"
        if chave not in self._providers:
            classe = {"SP": DareSPProvider, "ES": DuaESProvider, "GNRE": GnreProvider}[chave]
            self._providers[chave] = classe(self._certificado, self.ambiente)
        return self._providers[chave]

    def transmitir(self, uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras) -> Guia:
        return self._provider(uf_destino).transmitir(
            uf_destino, valor, chave_nfe, vencimento, cnpj_emitente, **extras
        )

    def consultar(self, protocolo_ou_id, uf_destino) -> Guia:
        return self._provider(uf_destino).consultar(protocolo_ou_id, uf_destino)

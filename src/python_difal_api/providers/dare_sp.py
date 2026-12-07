"""DARE de São Paulo. A URL e a autenticação ainda não têm manual oficial."""

from .._base import DifalBase
from ..models import DadosGuia, Guia

_MENSAGEM = "DARE-SP aguardando documentação oficial da SEFAZ-SP/Prodesp"

# Códigos informados como oficiais da SEFAZ-SP. Sem URL e sem chamada HTTP.
CODIGOS_DIFAL = {
    "10101": {
        "receita": "101-6",
        "descricao": "DIFAL outra UF, contribuinte sem cadastro em SP",
    },
    "10201": {
        "receita": "102-8",
        "descricao": "DIFAL outra UF, contribuinte com cadastro em SP",
    },
    "1030": {
        "receita": "103-0",
        "descricao": "FECOEP DIFAL, contribuinte sem cadastro em SP",
    },
    "04602": {
        "receita": "046-2",
        "descricao": "DIFAL Simples Nacional (DeSTDA)",
    },
}


class DareSpProvider(DifalBase):
    def transmitir(self, dados: DadosGuia) -> Guia:
        """
        Transmite guia DARE-SP. Ainda não implementado.

        Args:
            dados (DadosGuia): Dados da guia (ignorados neste stub).

        Returns:
            Guia: Nunca retorna; o método sempre falha.

        Raises:
            NotImplementedError: sempre, pois a API DARE-SP aguarda documentação
                oficial da SEFAZ-SP/Prodesp.

        Documentação: Documentação oficial SEFAZ-SP/Prodesp ainda não publicada;
        contato api_dare_icms@fazenda.sp.gov.br.
        """
        raise NotImplementedError(_MENSAGEM)

    def consultar(self, numero_recibo: str, uf_destino: str) -> Guia:
        """
        Consulta guia DARE-SP. Ainda não implementado.

        Args:
            numero_recibo (str): Número do recibo (ignorado neste stub).
            uf_destino (str): UF de destino (ignorada neste stub).

        Returns:
            Guia: Nunca retorna; o método sempre falha.

        Raises:
            NotImplementedError: sempre, pois a API DARE-SP aguarda documentação
                oficial da SEFAZ-SP/Prodesp.

        Documentação: Documentação oficial SEFAZ-SP/Prodesp ainda não publicada;
        contato api_dare_icms@fazenda.sp.gov.br.
        """
        raise NotImplementedError(_MENSAGEM)

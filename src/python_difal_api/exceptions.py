"""Erros da biblioteca. Falha de negócio da SEFAZ não entra aqui."""


class DifalCredencialError(Exception):
    """Certificado ausente, ilegível, vencido ou com senha incorreta."""


class DifalValidacaoError(Exception):
    """Dados de entrada errados (UF, receita, chave, campos obrigatórios)."""


class DifalSefazError(Exception):
    """Falha SOAP ou HTTP sem corpo de negócio da SEFAZ."""

    def __init__(self, mensagem: str, codigo: str | None = None) -> None:
        self.codigo = codigo
        self.mensagem = mensagem
        texto = f"{codigo}: {mensagem}" if codigo else mensagem
        super().__init__(texto)

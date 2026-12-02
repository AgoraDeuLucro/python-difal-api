class DifalError(Exception):
    """Base de todas as exceções da biblioteca."""


class ErroCertificado(DifalError):
    """Certificado ausente, inválido ou senha incorreta."""


class ErroValidacao(DifalError):
    """Dados informados pelo usuário inválidos."""


class ErroSefaz(DifalError):
    """Falha ou rejeição retornada pelo serviço do governo."""

    def __init__(self, mensagem, codigo=None):
        super().__init__(mensagem)
        self.codigo = codigo

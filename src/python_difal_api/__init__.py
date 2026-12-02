"""Biblioteca para transmissão e consulta de guias de DIFAL."""
from .client import Difal
from .exceptions import ErroCertificado, ErroSefaz, ErroValidacao
from .models import Guia

__all__ = ["Difal", "Guia", "ErroCertificado", "ErroValidacao", "ErroSefaz"]

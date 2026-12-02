from pathlib import Path

import pytest

from apoio import SENHA, pfx
from python_difal_api import Difal
from python_difal_api.providers.gnre import GnreProvider


@pytest.fixture(scope="session")
def certificado(tmp_path_factory) -> Path:
    return pfx(tmp_path_factory.mktemp("cert"))


@pytest.fixture
def provedor(certificado) -> GnreProvider:
    return GnreProvider(str(certificado), SENHA, "homologacao")


@pytest.fixture
def difal(certificado) -> Difal:
    return Difal(str(certificado), SENHA, "homologacao")

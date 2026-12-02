# python-difal-api

Biblioteca Python para transmitir e consultar guias de **DIFAL do ICMS** com uma interface única. Quem usa não precisa saber qual serviço é chamado:

- **SP**: API REST SEFAZ-DARE (`httpx`) — estrutura pronta, com TODOs.
- **ES**: Web Service SOAP DUA-e (`zeep`) — estrutura pronta, com TODOs.
- **Demais UFs**: GNRE Nacional v2.00 (`zeep`: GnreConfigUF, GnreLoteRecepcao, GnreResultadoLote) — funcional.

## Instalação

```bash
pip install -e ".[dev]"
cp .env.example .env   # e exporte as variáveis
```

## Configuração

Certificado e-CNPJ (.pfx) e senha vêm de variáveis de ambiente (nunca no código):
`DIFAL_CERT_PATH`, `DIFAL_CERT_PASSWORD` e, opcionalmente, `DIFAL_AMBIENTE` (`homologacao` ou `producao`).

## Uso

```python
from python_difal_api import Difal

difal = Difal(certificado="/caminho/cert.pfx", senha="...", ambiente="homologacao")
# ou apenas Difal() para ler tudo das variáveis de ambiente

guia = difal.transmitir(
    uf_destino="RJ", valor="150.00", chave_nfe="3" * 44,
    vencimento="2026-12-10", cnpj_emitente="12345678000199",
)
print(guia.status, guia.protocolo)

guia = difal.consultar(guia.protocolo, "RJ")
if guia.status == "emitida":
    print(guia.linha_digitavel, guia.codigo_barras, guia.pix)
else:
    print(guia.mensagens_erro)
```

`Guia` possui: `status`, `protocolo`, `linha_digitavel`, `codigo_barras`, `pix`, `pdf_base64`, `mensagens_erro`.

Exceções: `ErroCertificado`, `ErroValidacao`, `ErroSefaz`.

## Testes

```bash
pytest
```

Os testes usam respostas simuladas e não chamam os serviços reais.

> As URLs/WSDLs e alguns campos (marcados com `TODO`) devem ser conferidos na documentação oficial antes do uso em produção.

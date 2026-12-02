# python_difal_api

Cliente Python para transmitir e consultar guias de DIFAL do ICMS. A biblioteca fala com o serviço do governo e devolve uma `Guia`. Não grava, não pagina e não controla fila: isso fica com o backend que importa o pacote.

São Paulo (DARE) e Espírito Santo (DUA) ainda não estão implementados. As demais UFs usam a GNRE Nacional, versão 2.00.

## Instalação

```bash
pip install git+https://github.com/AgoraDeuLucro/python-difal-api.git
```

Requer Python 3.10+.

## Configuração

O certificado e-CNPJ (arquivo `.pfx`) e a senha vêm de variáveis de ambiente. Não fixe esses valores no código.

```bash
DIFAL_CERT_PATH=/caminho/certificado.pfx
DIFAL_CERT_SENHA=senha-do-certificado
```

Há um modelo em [.env.example](.env.example).

`Difal` também aceita `certificado` e `senha` no construtor. Se vierem vazios, as variáveis acima são lidas.

O ambiente padrão é `homologacao` (`https://www.testegnre.pe.gov.br`). O portal de homologação usa um certificado de servidor autoassinado, então a verificação TLS do servidor fica desligada só nesse ambiente. Em `producao` (`https://www.gnre.pe.gov.br`) a verificação TLS permanece ligada.

## Exemplo

Uma chamada emite uma guia e uma receita. A partilha do DIFAL é `100102` e o FCP é `100129`. Se a UF exigir campo extra, informe em `campos_extras`. A biblioteca não decide essa regra.

```python
from datetime import date
from decimal import Decimal

from python_difal_api import CampoExtra, Difal

difal = Difal(ambiente="homologacao")

guia = difal.transmitir(
    uf_destino="MG",
    valor=Decimal("150.00"),
    chave_nfe="35260612345678000199550010000000011234567890",
    vencimento=date(2026, 12, 15),
    cnpj_emitente="12345678000199",
    receita="100102",
    razao_social_emitente="Empresa Exemplo LTDA",
    uf_emitente="SP",
    municipio_emitente="3550308",
    endereco_emitente="Rua Exemplo, 100",
    cep_emitente="01001000",
    campos_extras=[CampoExtra(codigo="36", valor="texto exigido pela UF", tipo="T")],
)

print(guia.status, guia.numero_recibo)

resultado = difal.consultar(guia.numero_recibo, uf_destino="MG")
print(resultado.status, resultado.linha_digitavel, resultado.pix_copia_cola)
```

`guia.status` pode ser `recebido`, `processando`, `emitida` ou `rejeitado`. Rejeição de negócio (código e mensagem no XML) volta na própria `Guia`, em `mensagens`. Na GNRE, `protocolo` e `numero_recibo` recebem o número do recibo do lote.

Para validar o certificado e a conexão sem gerar guia:

```python
regras = difal.consultar_regras_uf("MG", "100102")
print(regras["situacao"], regras["receitas"])
```

`SP` e `ES` levantam `NotImplementedError` em `transmitir`, `consultar` e `consultar_regras_uf`.

## Erros

| Exceção | Quando |
| --- | --- |
| `DifalCredencialError` | Arquivo ausente, PFX ilegível, senha incorreta ou certificado fora da validade. Acontece antes de qualquer rede. |
| `DifalValidacaoError` | UF, receita, chave, CNPJ ou outro campo de entrada inválido. |
| `DifalSefazError` | Falha SOAP ou HTTP sem corpo de negócio, depois do retry. |

Erro de rede e HTTP 5xx são repetidos até 5 vezes. A espera entre as tentativas dobra a partir de 2 segundos e não passa de 60. HTTP 4xx e fault SOAP não são repetidos.

## Testes

```bash
pip install -e ".[dev]"
pytest
```

Os testes usam respostas SOAP simuladas e não chamam o portal.

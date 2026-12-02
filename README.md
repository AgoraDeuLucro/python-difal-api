# python_difal_api

Cliente Python para transmitir e consultar guias de DIFAL do ICMS. A biblioteca fala com o serviço do governo e devolve uma `Guia`. Não grava, não pagina e não controla fila: isso fica com o backend que importa o pacote.

Espírito Santo usa o DUA-e da SEFAZ-ES. As demais UFs, exceto São Paulo, usam a GNRE Nacional, versão 2.00. São Paulo aguarda a documentação oficial da SEFAZ-SP; o pedido de acesso é feito em `api_dare_icms@fazenda.sp.gov.br`.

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

O ambiente padrão é `homologacao`. Nesse ambiente a verificação TLS do servidor fica desligada em todos os providers, não só na GNRE. Em `producao` a verificação permanece ligada. O host da GNRE em homologação é `https://www.testegnre.pe.gov.br` e em produção `https://www.gnre.pe.gov.br`.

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

No Espírito Santo, a receita `100102` usa o serviço `3867` (receita `386-7`, ICMS diferencial de alíquota). Informe a área em `campos_extras` com o código `cArea`. O município precisa ter 5 dígitos. A receita `100129` (FCP, receita estadual `162-7`) também exige `CampoExtra` com código `cServ`, porque a SEFAZ não publica esse código de serviço. A consulta usa, nesta ordem, o `cnpj` informado em `consultar`, a variável `DIFAL_ES_CNPJ_PESSOA` e o CNPJ do certificado.

O envelope SOAP segue o manual 1.01b (seções 4.1.2, 4.2 e 4.3): namespace `http://www.sefaz.es.gov.br/duae`, header `DuaServiceHeader` e o XML de negócio dentro de `duaDadosMsg`. A SOAPAction padrão é `{namespace}/{metodo}`. Confira esse formato e a `soapAction` no WSDL real (`DuaService.asmx?wsdl`) antes de produção. `DuaEsProvider.envelope` troca o namespace, o header, o nome do wrapper e a action (`acao`).

A emissão e o PDF do DUA-e não são repetidos. Só a consulta repete, e apenas em HTTP 5xx sem corpo SOAP, timeout ou erro de conexão. HTTP 4xx sem corpo vira `DifalSefazError` na primeira tentativa. Fault também não é repetido. XML de negócio com `cStat`, mesmo em 4xx ou 5xx, volta como `Guia`.

```python
guia = difal.transmitir(
    uf_destino="ES",
    valor=Decimal("150.00"),
    chave_nfe="35260612345678000199550010000000011234567890",
    vencimento=date(2026, 12, 15),
    cnpj_emitente="12345678000199",
    razao_social_emitente="Empresa Exemplo LTDA",
    uf_emitente="SP",
    municipio_emitente="57053",
    endereco_emitente="Rua Exemplo, 100",
    campos_extras=[CampoExtra(codigo="cArea", valor="1902")],
)
```

São Paulo levanta `NotImplementedError` em `transmitir` e `consultar`. `consultar_regras_uf` continua sem implementação para SP e ES.

## Erros

| Exceção | Quando |
| --- | --- |
| `DifalCredencialError` | Arquivo ausente, PFX ilegível, senha incorreta ou certificado fora da validade. Acontece antes de qualquer rede. |
| `DifalValidacaoError` | UF, receita, chave, CNPJ ou outro campo de entrada inválido. |
| `DifalSefazError` | Falha SOAP ou HTTP sem corpo de negócio, depois do retry. |

Erro de rede e HTTP 5xx são repetidos até 5 vezes. No DUA-e, a repetição fica só na consulta e só em HTTP 5xx sem corpo SOAP, timeout ou erro de conexão. A espera entre as tentativas dobra a partir de 2 segundos e não passa de 60. Fault SOAP e HTTP 4xx sem corpo não são repetidos.

## Testes

```bash
pip install -e ".[dev]"
pytest
```

Os testes usam respostas SOAP simuladas e não chamam o portal.

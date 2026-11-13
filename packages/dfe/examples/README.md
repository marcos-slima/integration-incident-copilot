# Exemplos de integração do FISC

Clientes externos, em Python e TypeScript, para o **Fiscal Incident Support Copilot**.
Os exemplos usam somente os contratos HTTP públicos do core/FISC; não importam
`app`, `dfe_copilot`, o IIC ou qualquer módulo interno.

O recorte fiscal demonstrado é **NF-e modelo 55, leiaute 4.00**. Os XMLs são
sintéticos. `nfe_valida.xml` é bem-formado e contém o envelope fiscal mínimo para
uma demonstração; não é um documento autorizado. `nfe_invalida.xml` é
deliberadamente malformado e serve para testar a resposta de análise segura.

## Pré-requisitos

- FISC local em execução, por exemplo em `http://127.0.0.1:8003`;
- Python 3.11+ e `httpx` (`python -m pip install -r python/requirements.txt`);
- Node.js 20+ e TypeScript instalado no workspace (`npm install` na raiz);
- `FISC_API_KEY` para REST, MCP e descoberta autenticada;
- `FISC_A2A_API_KEY` para A2A;
- `FISC_EVENT_MESH_API_KEY` para CloudEvents;
- Redis e worker RQ somente para `rest_async.py`/`rest-async.ts`;
- MCP habilitado no servidor para os clientes MCP;
- AMQP não é necessário para o exemplo CloudEvents: ele usa o webhook HTTP.

Copie `.env.example` para o ambiente do shell. Os exemplos não carregam `.env`
automaticamente, para não ocultar de onde as credenciais vêm:

```bash
set -a; . packages/dfe/examples/.env.example; set +a
export FISC_API_KEY='<chave fornecida pelo operador>'
export FISC_A2A_API_KEY='<chave fornecida pelo operador>'
export FISC_EVENT_MESH_API_KEY='<chave fornecida pelo operador>'
```

Não substitua os marcadores acima por valores em arquivos versionados.

## Execução Python

```bash
cd packages/dfe/examples
python -m pip install -r python/requirements.txt
PYTHONPATH=python python python/rest_sync.py
PYTHONPATH=python python python/rest_async.py       # Redis + worker
PYTHONPATH=python python python/mcp_client.py       # MCP habilitado
PYTHONPATH=python python python/a2a_client.py
PYTHONPATH=python python python/cloudevent.py
PYTHONPATH=python python python/discovery.py
```

## Execução TypeScript

```bash
npx --no-install tsc -p packages/dfe/examples/typescript/tsconfig.json
node packages/dfe/examples/typescript/dist/rest-sync.js
node packages/dfe/examples/typescript/dist/rest-async.js       # Redis + worker
node packages/dfe/examples/typescript/dist/mcp-client.js       # MCP habilitado
node packages/dfe/examples/typescript/dist/a2a-client.js
node packages/dfe/examples/typescript/dist/cloudevent.js
node packages/dfe/examples/typescript/dist/discovery.js
```

Python e TypeScript usam o mesmo comportamento e os mesmos campos públicos.
Os clientes MCP fazem o handshake `initialize`, a notificação
`notifications/initialized` e `tools/call`. O cliente A2A faz `message/send` e,
quando há um id, `tasks/get`.

## Interfaces e autenticação

| Exemplo | Endpoint/protocolo | Autenticação | Natureza | Dependência |
|---|---|---|---|---|
| `rest_sync` | `POST /diagnose` | `X-API-Key` | síncrono, somente leitura externa | FISC |
| `rest_async` | `POST /diagnose/async` + polling | `X-API-Key` | assíncrono, somente leitura externa | Redis + worker |
| `mcp_client` | `/mcp/`, MCP Streamable HTTP | `X-API-Key` | ferramenta `diagnose_incident`, somente leitura | MCP habilitado |
| `a2a_client` | `POST /a2a`, JSON-RPC 2.0 | `X-A2A-Api-Key` | agente para agente | FISC |
| `cloudevent` | `POST /events/incident`, CloudEvents 1.0 | `X-Event-Mesh-Api-Key` | ingestão assíncrona (`202`) | webhook; broker não requerido |
| `discovery` | `/health`, `/ready`, `/domain-plugins` | `/health` público; catálogo autenticado | consulta/descoberta | FISC |

A sessão web (`POST /auth/login`) é usada pela SPA do FISC e não é utilizada
pelos exemplos de máquina. Ela emite cookie `HttpOnly`; não há senha ou cookie
no código destes clientes.

## Erros tratados

Os clientes falham com mensagem curta para:

- HTTP 401/403: credencial ausente ou inválida;
- HTTP 409: `X-Core-Contract-Version` incompatível;
- HTTP 422: payload, CloudEvent ou contexto inválido;
- HTTP 503: serviço, Redis ou dependência indisponível;
- timeout/rede indisponível;
- resposta JSON/SSE inválida;
- job assíncrono que não termina no prazo configurado.

O XML inválido é enviado pelo mesmo contrato; o FISC pode responder 200 com um
finding de XML recusado, pois isso é um resultado de diagnóstico, não uma falha
de transporte.

## Descoberta e limites

`/domain-plugins` publica o schema do plugin `dfe`. A autenticação e o conteúdo
do diagnóstico são do deployment do FISC. As ferramentas MCP e a UI não criam,
fecham, reenviam, cancelam ou inutilizam documentos. A confirmação de uma causa
continua dependente das evidências e, quando indicado, de revisão humana.

## Verificações locais

Na raiz do repositório:

```bash
uv run pytest packages/dfe/examples/tests/test_examples_contract.py -q
npx --no-install tsc -p packages/dfe/examples/typescript/tsconfig.json --noEmit
```

Essas verificações não fazem chamadas de rede, não exigem credenciais e não
provam a disponibilidade de Redis, MCP, AMQP, LLM ou SEFAZ. Para provar o
ambiente local, execute os clientes com o FISC em execução e as variáveis
configuradas pelo operador.

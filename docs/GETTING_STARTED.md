# Getting Started — Integration Incident Copilot

Guia para preparar o ambiente local, indexar documentos e executar um primeiro
**diagnóstico de demonstração**. Os comandos usam Bash, a partir da raiz do
repositório. Execute cada bloco na ordem e prossiga somente se terminar sem erro.
O tempo depende dos downloads, da compilação de dependências e do hardware;
o primeiro diagnóstico também pode carregar modelos em memória.

O caminho principal usa **API nativa + infraestrutura em containers + Ollama no
host**. PostgreSQL é opcional nesse modo. A alternativa com API em container
está no passo 6.

Depois da preparação inicial, use o [Guia de uso diário](USO_DIARIO.md)
para iniciar o ambiente com um único comando.

> **Escopo deste checkout:** o workspace Python ainda usa `packages/core` e
> O produto fiscal (FISC) vive no repositório canônico separado; este checkout mantém `packages/core`/`packages/core-ui` (compatibilidade) e a UI do IIC.
> Preserve esses diretórios para instalar este checkout. São snapshots de
> compatibilidade: a plataforma compartilhada evolui no Copilot Platform e o
> produto fiscal no FISC. Veja [Responsabilidades entre repositórios](REPOSITORY_OWNERSHIP.md).
> Este guia acompanha os arquivos locais; não comprova instalação de releases
> publicados nem conexão com sistemas empresariais reais.

## Pré-requisitos

| Requisito | Uso | Verificar |
|---|---|---|
| Git | Obter o código | `git --version` |
| Python 3.12+ | API e ferramentas; a imagem usa Python 3.12 | `python3 --version` |
| uv | Instalar com o lock do projeto | `uv --version` |
| Docker Engine + plugin Compose v2 | Infraestrutura do roteiro | `docker version` e `docker compose version` |
| Ollama | LLM e embeddings locais por padrão | `ollama --version` |
| Node.js e npm | Compilar a interface no modo nativo | `node --version` e `npm --version` |

Para o frontend, use Node.js **22.13+ na linha 22**, atendendo aos requisitos do
Vite e das ferramentas transitivas no `package-lock.json`. O Dockerfile usa
`node:22-slim`. Node não é necessário no host para executar somente a API ou
compilar a imagem Docker.

O hardware precisa comportar o modelo configurado em RAM/VRAM; este guia não
estabelece um mínimo universal. A instalação inicial também baixa dependências,
imagens e modelos de embeddings/reranking. Sem Docker, forneça os serviços
externamente e ajuste as URLs; o roteiro abaixo pressupõe Docker.

## 1. Obtenha o código e prepare o ambiente

Em uma instalação nova:

```bash
git clone https://github.com/marcos-slima/integration-incident-copilot.git
cd integration-incident-copilot
```

Se já estiver no checkout, continue nele. Confira a revisão e instale:

```bash
git branch --show-current
git rev-parse --short HEAD
test -e .env || cp .env.example .env
chmod 600 .env
uv sync --locked --dev
```

`--locked` exige coerência entre os manifests e `uv.lock`. Se falhar, investigue
a divergência antes de atualizar o lock. Se uma dependência nativa precisar de
compilação, consulte os pacotes de sistema do estágio `builder` no
[Dockerfile](../Dockerfile), incluindo compilador, OpenSSL, SASL e `pkg-config`
para AMQP com TLS.

O comando preserva um `.env` existente. Esse arquivo contém segredos: não o
publique. Variáveis exportadas no terminal prevalecem sobre o `.env` na
aplicação e também podem alterar a interpolação do Compose.

### Segredos exigidos pelo Compose e pela aplicação

O Compose exige `POSTGRES_PASSWORD`, `GRAFANA_PASSWORD` e `NEO4J_PASSWORD`
durante a interpolação, inclusive com os respectivos perfis inativos.
`LLM_CREDENTIALS_MASTER_KEY` é obrigatória quando `DATABASE_URL` está configurada:
ela protege credenciais e evidências persistidas (DA-60).

O bloco abaixo preenche valores ausentes ou vazios, preserva os existentes e
recusa definições ativas duplicadas antes de escrever. Não imprime segredos.
`API_KEY` permite autenticar chamadas de máquina com uma chave estável;
`SESSION_SECRET` mantém a assinatura dos cookies entre reinicializações.

```bash
uv run --locked python - <<'PY'
import re
import secrets
from collections import Counter
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key

path = Path('.env')
keys = re.findall(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=',
                  path.read_text(), flags=re.MULTILINE)
duplicates = sorted(key for key, count in Counter(keys).items() if count > 1)
if duplicates:
    raise SystemExit('Remova as definições duplicadas no .env: ' + ', '.join(duplicates))

values = dotenv_values(path, interpolate=False)
for key in ('POSTGRES_PASSWORD', 'GRAFANA_PASSWORD', 'NEO4J_PASSWORD',
            'API_KEY', 'SESSION_SECRET', 'LLM_CREDENTIALS_MASTER_KEY'):
    if not values.get(key):
        value = (Fernet.generate_key().decode() if key == 'LLM_CREDENTIALS_MASTER_KEY'
                 else secrets.token_urlsafe(32))
        set_key(str(path), key, value)
print('Segredos locais configurados; valores existentes preservados.')
PY
```

```bash
docker compose config -q
```

Sem saída e com retorno zero, a configuração foi interpolada. Isso **não**
verifica conexões nem credenciais no banco. Não regenere senhas de volumes
existentes nem a chave Fernet de dados já cifrados.

## 2. Prepare o Ollama e os modelos

Com o serviço Ollama ativo no host:

```bash
ollama list
ollama pull qwen3.6:35b-a3b
ollama pull nomic-embed-text
```

Se `ollama list` não alcançar o servidor, inicie o serviço da sua instalação.
Em uma instalação sem serviço, execute `ollama serve` em outro terminal.
Não inicie outro servidor se a porta 11434 já estiver ocupada.

No modo nativo, mantenha estes valores no `.env`, editando as linhas existentes:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_HOST=http://127.0.0.1:11434
LLM_MODEL=qwen3.6:35b-a3b
EMBEDDING_BACKEND=ollama
EMBEDDING_MODEL=nomic-embed-text
QDRANT_URL=http://127.0.0.1:6333
GRAPH_RAG_ENABLED=false
```

São os defaults deste checkout. O LLM e o modelo de embeddings cumprem funções
diferentes; baixar apenas o LLM não prepara a indexação.

## 3. Suba a infraestrutura e configure a persistência

### Ambiente mínimo: Qdrant

```bash
docker compose up -d --wait qdrant
docker compose ps
```

O Qdrant fica em `http://127.0.0.1:6333`. Para usar a API nativa sem PostgreSQL,
deixe `DATABASE_URL` ausente ou vazia e pule para o passo 4.

### Com PostgreSQL: configure a URL e aplique as migrações

```bash
docker compose --profile observability up -d --wait qdrant postgres
```

O PostgreSQL deste Compose inicializa usuário e banco como `iic`. Para um banco
novo local, o bloco abaixo usa a senha do `.env` e a porta publicada, sem `grep`,
sem imprimir a senha e sem acrescentar outra definição de `DATABASE_URL`.
Uma URL já preenchida é preservada: confirme o destino antes de migrar.

```bash
uv run --locked python - <<'PY'
import re

from dotenv import dotenv_values, set_key

values = dotenv_values('.env', interpolate=False)
if values.get('DATABASE_URL'):
    print('DATABASE_URL já configurada; confirme o destino antes de migrar.')
else:
    password = values.get('POSTGRES_PASSWORD') or ''
    if not re.fullmatch(r'[A-Za-z0-9_-]+', password):
        raise SystemExit('Senha ausente ou fora do formato URL-safe gerado no passo 1. '
                         'Configure DATABASE_URL manualmente para a senha existente.')
    port = int(values.get('POSTGRES_HOST_PORT') or '5432')
    url = f'postgresql+asyncpg://iic:{password}@127.0.0.1:{port}/iic'
    set_key('.env', 'DATABASE_URL', url)
    print('DATABASE_URL local configurada.')
PY
```

Esse atalho atende às senhas URL-safe geradas no passo 1. Senhas preexistentes
com caracteres especiais exigem codificação na URL. Há também uma limitação
no `alembic/env.py` atual: ele passa a URL ao ConfigParser sem escapar `%`.
Assim, URLs com escapes percentuais exigem corrigir essa compatibilidade antes
de usar o CLI; não substitua a senha de um banco existente para contornar isso.

Aplique e confira as migrações em **comandos separados**, sem `\` no final:

```bash
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

- `upgrade head` aplica migrações pendentes e pode alterar estrutura e dados.
- `current` mostra a revisão instalada.
- `check` procura diferenças entre o schema e os modelos.

O Alembic lê `DATABASE_URL` por `app.config.settings` e troca o driver `asyncpg`
por `psycopg2` para o CLI síncrono. A API continua assíncrona. Revise o destino
e as migrações pendentes antes de aplicá-las em um banco compartilhado.

Para Grafana, depois das migrações, defina `GRAFANA_ROOT_URL=http://localhost:3002`
no `.env` e execute:

```bash
docker compose --profile observability up -d grafana
```

Acesse `http://127.0.0.1:3002`, com usuário inicial `admin` e `GRAFANA_PASSWORD`.
O Compose publica 3002 por padrão, mas usa 3001 como default de sua URL pública;
o ajuste acima mantém os redirecionamentos coerentes. Para usuário de banco
somente leitura, consulte `.env.example` e [Deployment](DEPLOYMENT.md).

### Perfis e serviços opcionais

| Perfil | Serviços | Configuração adicional |
|---|---|---|
| Sem perfil | `api`, `qdrant` | `up` sem nomes também inicia a API; no modo nativo selecione só a infraestrutura |
| `observability` | `postgres`, `grafana`, `reporter` | Migrações e credenciais; `reporter` é um processo de execução única |
| `async` | `redis`, `worker` | `REDIS_URL` no nativo; `CONTAINER_REDIS_URL` com host `redis` nos containers |
| `graphrag` | `neo4j` | `GRAPH_RAG_ENABLED=true`, URI e credenciais |
| `container-ollama` | `ollama` | Ativar o perfil não troca a URL usada pela API |
| `mailpit` / `messagepit` | `mailpit` / `messagepit` | Inspeção de mensagens; não habilita um provedor SMS no app |

Para GraphRAG, suba o serviço:

```bash
docker compose --profile graphrag up -d --wait neo4j
```

Edite o `.env`, usando a `NEO4J_PASSWORD` já configurada:

```dotenv
GRAPH_RAG_ENABLED=true
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
```

A interface do Neo4j fica em `http://127.0.0.1:7474`. `NEO4J_AUTH` só inicializa
credenciais em um volume novo. Reinicie a API após mudar suas configurações.

## 4. Indexe a base de conhecimento

Com Qdrant e o modelo de embeddings disponíveis:

```bash
uv run --locked python -m app.rag.ingest --target incidents
```

A raiz primária é `data/knowledge_base/`, pesquisada recursivamente. Se não
houver `.md`, `.pdf` ou `.epub` nela, o ingest usa `data/sample_docs/`.
O fluxo é incremental e grava o estado local da ingestão.

| Opção | Efeito |
|---|---|
| Sem reset | Processa documentos novos ou alterados |
| `--reset-state` (alias `--reset`) | Limpa o controle local e reprocessa os arquivos; não apaga a collection |
| `--reset-collection` | Apaga a collection do target e a reconstrói; também limpa o estado local |

Use `--reset-collection` somente quando puder reconstruir todo o índice, como
ao trocar o backend/modelo de embeddings ou o schema vetorial. `--reset` não
substitui essa operação. Ingestão e consulta precisam da mesma configuração
de embeddings para a collection utilizada.

O RAG usa o índice vetorial; também há regras determinísticas e raciocínio do
LLM. Adicionar documentos não treina o modelo nem garante uma resposta correta.
A busca web é opt-in (`WEB_SEARCH_ENABLED=false` por padrão), sujeita à política
de saída de dados, e não é necessária para esta demonstração.

## 5. Execute a aplicação nativa e o primeiro diagnóstico

### Compile a interface

Na raiz do repositório:

```bash
npm ci
npm run build -w @copilot/iic-ui
```

O build gera `static/dist/`, servido pelo FastAPI. Sem ele, a API pode subir,
mas `GET /` retorna 404. Para desenvolvimento da UI, execute
`npm run dev -w @copilot/iic-ui` em outro terminal e abra o endereço mostrado
pelo Vite (normalmente `http://localhost:5173`); mantenha a API na porta 8000.

### Configure o login local

Sem `WEB_UI_USERS` e sem usuários ativos no banco, o login é fechado.
O bloco abaixo cria o bootstrap `operador`, solicita a senha sem exibi-la e
grava somente o hash. Preserva um bootstrap já existente. Execute em um
terminal interativo.

```bash
uv run --locked python - <<'PY'
from getpass import getpass

from app.auth import hash_password
from dotenv import dotenv_values, set_key

if dotenv_values('.env').get('WEB_UI_USERS'):
    print('WEB_UI_USERS já configurado; use o login existente.')
else:
    password = getpass('Senha do operador local: ')
    if not password:
        raise SystemExit('A senha não pode ficar vazia.')
    if password != getpass('Confirme a senha: '):
        raise SystemExit('As senhas não coincidem; nenhuma alteração realizada.')
    set_key('.env', 'WEB_UI_USERS', 'operador:' + hash_password(password))
    print('Bootstrap operador configurado.')
PY
```

### Inicie a API

```bash
uv run --locked uvicorn iic_copilot.main:app --host 127.0.0.1 --port 8000 --reload
```

`iic_copilot.main:app` é a entrada ASGI do produto e usa o SDK compartilhado.
Em outro terminal, confira:

```bash
curl --fail-with-body http://127.0.0.1:8000/health
curl --fail-with-body http://127.0.0.1:8000/ready
```

`/health` verifica a vida do processo; `/ready` avalia dependências e pode
retornar 503. Nenhum dos dois prova que um diagnóstico completo está correto.

Abra `http://127.0.0.1:8000`, entre com o usuário configurado e escolha um caso
de demonstração. Sem credenciais de conectores reais, use, por exemplo, RFC com
identificador `RFC-IDOC-51-DEMO` e descrição `IDoc travado em status 51`.
Os dados desse conector são **simulados**; não representam leitura de um sistema
SAP real. Avalie evidências e recomendações sem presumir um texto ou nível de
confiança específico.

Como alternativa à UI, execute o pipeline diretamente pelo CLI:

```bash
uv run --locked python -m app.agent.graph "IDoc travado em status 51" --interface rfc --id RFC-IDOC-51-DEMO --debug
```

### Depuração no VS Code

Iniciar o Uvicorn no terminal **não conecta automaticamente um debugger**.
Selecione `.venv/bin/python` como interpretador e use uma configuração `debugpy`.
A configuração `Debug: FastAPI (uvicorn)` em `.vscode/launch.json` usa a entrada
do produto, sem reload. Para criar uma configuração equivalente, use:

```json
{
  "name": "Debug: IIC API",
  "type": "debugpy",
  "request": "launch",
  "module": "uvicorn",
  "args": ["iic_copilot.main:app", "--host", "127.0.0.1", "--port", "8000"],
  "cwd": "${workspaceFolder}",
  "console": "integratedTerminal",
  "justMyCode": false
}
```

Pare o servidor anterior antes de usar F5. O exemplo evita o processo extra do
reload e permite entrar no core compartilhado. Jobs do worker assíncrono exigem
uma sessão de depuração própria.

## 6. Alternativa: API em container

Complete a configuração, a indexação e as migrações anteriores. Pare a API
nativa para liberar a porta 8000. A imagem compila a UI; não exige Node no host.

O `x-common-env` do Compose injeta configurações com precedência sobre o `.env`
montado no container:

| Serviço | API nativa | API no Compose |
|---|---|---|
| Qdrant | `http://127.0.0.1:6333` | `http://qdrant:6333` |
| PostgreSQL | `127.0.0.1:5432` | `postgres:5432`, ou `CONTAINER_DATABASE_URL` |
| Neo4j | `bolt://127.0.0.1:7687` | `bolt://neo4j:7687`, ou `CONTAINER_NEO4J_URI` |
| Ollama no host | `http://127.0.0.1:11434` | `http://host.docker.internal:11434` |
| Redis, se habilitado | `REDIS_URL` com loopback | `CONTAINER_REDIS_URL` com host `redis` |

Os valores nativos podem continuar no `.env`; os overrides mudam o endereço
efetivo no container. Portas publicadas personalizadas, como `POSTGRES_HOST_PORT`,
mudam o acesso pelo host, não as portas internas.

**Neste Compose, a API recebe uma `DATABASE_URL` preenchida por padrão.**
Suba o PostgreSQL e migre-o antes da API, mesmo que tenha pulado o banco no
roteiro nativo. Para banco externo, configure `CONTAINER_DATABASE_URL` e
aplique as migrações nesse mesmo destino.

O Ollama no host deve escutar em uma interface acessível pela rede Docker;
escutar somente em `127.0.0.1` não atende o container. Consulte o cenário C de
[Deployment](DEPLOYMENT.md) e restrinja o acesso à rede necessária. O perfil
`container-ollama` sozinho não altera `OLLAMA_HOST`, fixo no Compose.

```bash
docker compose --profile observability up -d --wait postgres qdrant
docker compose --profile observability up -d --build api
docker compose ps
docker compose logs --tail 80 api
```

Abra `http://127.0.0.1:8000` e repita os checks do passo 5. Evite `up -d` sem
selecionar serviços neste roteiro: `observability` também inclui o `reporter`,
que não é necessário para o primeiro diagnóstico.

O Compose monta apenas `data/sample_docs/` na API. A indexação no host usa o
mesmo Qdrant, mas os arquivos locais de `data/knowledge_base/` não passam a
existir no container automaticamente. Para reindexar pelo container, configure
o volume da fonte de documentos que pretende usar.

## 7. Expanda a base de conhecimento

Para manter os exemplos junto dos seus documentos:

```bash
mkdir -p data/knowledge_base
cp -n data/sample_docs/*.md data/knowledge_base/
```

Ao encontrar o primeiro arquivo suportado na raiz primária, o ingest deixa
de ler o fallback. Isso altera a fonte da ingestão; não apaga automaticamente
os pontos antigos do Qdrant.

Crie um arquivo por problema, com termos exatos, contexto, sintomas, hipóteses,
passos de investigação e critérios de validação. Exemplo fictício para salvar
em um arquivo Markdown dentro de `data/knowledge_base/`:

```markdown
# Falha de autorização em uma chamada RFC — exemplo fictício

## Sintoma
Uma chamada RFC retorna erro de autorização para o usuário técnico.

## Hipóteses
- Autorizações insuficientes para a função ou operação executada.
- Usuário bloqueado ou credencial inválida, conforme a mensagem recebida.

## Investigação
1. Registrar horário, destino RFC, usuário técnico e mensagem exata.
2. Com a equipe responsável, verificar o estado do usuário e os logs.
3. Correlacionar uma análise de autorização com a chamada que falhou.

## Resolução e validação
Aplicar o ajuste mínimo aprovado e repetir a chamada pelo mesmo caminho.
Registrar a evidência de sucesso e eventuais restrições restantes.
```

Depois de salvar, repita a ingestão incremental do passo 4. O documento fica
elegível para recuperação; sua presença não garante seleção em toda consulta.
Remova credenciais e dados pessoais antes de indexar. PDFs e EPUBs são
suportados, mas a extração pode perder estrutura de tabelas.

## 8. Configure conectores reais

Com `.env.example` sem credenciais empresariais, os conectores de demonstração
usam mocks. Configurar endpoints pode ativar chamadas reais: revise o destino
e as permissões. Configuração preenchida não equivale a validação contra uma
instância real; veja a matriz em [Arquitetura](ARCHITECTURE.md) e os procedimentos
em [Conectores](CONNECTORS.md).

| Conector | Campos no `.env` |
|---|---|
| OData | `ODATA_SERVICE_URL`, `ODATA_OAUTH_TOKEN_URL`, `ODATA_CLIENT_ID`, `ODATA_CLIENT_SECRET` |
| RFC | `SAP_ASHOST`, `SAP_SYSNR`, `SAP_CLIENT`, `SAP_USER`, `SAP_PASSWORD`; requer PyRFC e SAP NW RFC SDK |
| ServiceNow | `SERVICENOW_INSTANCE_URL`, `SERVICENOW_USERNAME`, `SERVICENOW_PASSWORD` |

`LD_LIBRARY_PATH` sozinho não instala PyRFC nem o SDK. Essas dependências não
são necessárias para o caso RFC simulado. Reinicie a API após mudar o `.env`.

## 9. Provedores LLM alternativos

Para OpenAI ou Azure OpenAI no modo nativo, instale o extra:

```bash
uv sync --locked --dev --extra openai
```

Preencha **uma** configuração de provider no `.env`, com os valores da sua
implantação. Não acrescente blocos com chaves repetidas.

| Provider | Campos |
|---|---|
| OpenAI ou endpoint compatível | `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `LLM_MODEL`; `OPENAI_BASE_URL` quando aplicável |
| Azure OpenAI | `LLM_PROVIDER=azure_openai`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT` |

O gateway aplica soberania por origem. Os defaults `DATA_SOVEREIGNTY_MODE=strict`
e `SENSITIVITY_DEFAULT=confidential` bloqueiam envio confidencial para cloud.
Quando a política da implantação permitir esse envio, configure em conjunto:

```dotenv
DATA_SOVEREIGNTY_MODE=cloud_with_dlp
CONFIDENTIAL_ALLOWED_ORIGINS=https://api.openai.com
```

Troque a origem pela real do seu serviço. Para demonstrações com dados
públicos, `SENSITIVITY_DEFAULT=public` pode ser adequado; dados reais de
conectores ou PII ainda influenciam a classificação. Confira a política efetiva
em `GET /llm/policy`, autenticado com `X-API-Key`.

No container, `LLM_PROVIDER=ollama` e `OLLAMA_HOST` estão fixos em `x-common-env`:
editar só o `.env` não troca esses campos. Um arquivo local
`docker-compose.override.yml` pode sobrescrever o provider:

```yaml
services:
  api:
    environment:
      LLM_PROVIDER: openai
```

Repita no `worker` se usado e recrie os serviços afetados. A imagem já inclui
o extra `openai`; mantenha credenciais no `.env`, sem colocá-las no YAML.

Trocar o LLM não troca os embeddings. Se deixar de usar Ollama também para
embeddings, configure `EMBEDDING_BACKEND=fastembed`, reconstrua a collection
com `--reset-collection` e mantenha ingestão e consulta com a mesma configuração.
O primeiro uso de FastEmbed também pode baixar modelos.

## Resolução de problemas

| Sintoma | Verificação e ação |
|---|---|
| Compose exige senha de perfil inativo | Configure as três senhas do passo 1 e rode `docker compose config -q` |
| Configuração não muda | Remova definições duplicadas; confira variáveis exportadas e overrides sem divulgar segredos |
| Falha de chave Fernet | Configure `LLM_CREDENTIALS_MASTER_KEY`; preserve a chave original de dados cifrados |
| Qdrant recusa conexão | Confira URL/porta e `docker compose ps`; suba `docker compose up -d --wait qdrant` |
| Host `postgres` não resolve no nativo | Use loopback e porta publicada em `DATABASE_URL` |
| Host `postgres` não resolve no container | Suba `postgres` ou configure `CONTAINER_DATABASE_URL` para um banco acessível |
| PostgreSQL rejeita senha | Confira a credencial do banco; editar `POSTGRES_PASSWORD` não muda a senha em um volume existente |
| Tabelas não existem | Rode as migrações no mesmo banco configurado para a API |
| Ollama/modelo indisponível | Confira `ollama list`, ambos os pulls e o endereço visto pelo processo |
| `GET /` retorna 404 | Compile a UI e reinicie a API para montar os assets |
| Login retorna 401 | Configure bootstrap ou usuário ativo no banco; chave de API não substitui login da UI |
| Porta 8000 ocupada | Pare a API nativa antes de iniciar a API em container, ou vice-versa |
| RAG vazio ou confiança baixa | Confira ingestão, documentos recuperados e identidade dos embeddings; reindexar não garante maior confiança |
| `libsapnwrfc.so` ausente | Para RFC real, confira SDK, PyRFC e bibliotecas; para mock, remova configurações RFC reais |

Para inspecionar os containers:

```bash
docker compose ps
docker compose logs --tail 80 qdrant postgres
```

Para encerrar os serviços do roteiro preservando os volumes:

```bash
docker compose --profile observability --profile graphrag down
```

Use `Ctrl+C` para a API nativa. `down -v` também remove volumes e dados
persistidos; não é uma etapa de encerramento deste guia.

## Verificações de desenvolvimento e próximos passos

Para quem alterou o projeto, execute testes e gate conforme
[Quality Gates](QUALITY_GATES.md) e `AGENTS.md`:

```bash
uv run --locked pytest tests/ -m "not integration" -v --tb=short --cov=app --cov-fail-under=80
PATH="$PWD/.venv/bin:$PATH" uv run --locked python scripts/quality_gate.py
```

Esses checks não substituem um diagnóstico executado com a infraestrutura e os
conectores reais. Para usar a interface, continue em [User Guide](USER_GUIDE.md);
para publicação, autenticação obrigatória e outros destinos, consulte
[Deployment](DEPLOYMENT.md).

# Troubleshooting

Guia de diagnóstico dos problemas mais comuns ao rodar o Integration
Incident Copilot. Instalação e configuração inicial estão em
[GETTING_STARTED.md](GETTING_STARTED.md).

> **Revisado na validação de 2026-10-07 (Bloco 5).** A versão anterior
> mandava trocar a readiness `/ready` por `/health`, o que desliga a
> readiness real. Também citava variáveis e atributos que não existem. Toda
> variável citada aqui é conferida pelo gate `docs_env_vars`.

## Conteúdo

1. [A API não sobe](#1-a-api-não-sobe)
2. [Consumidor AMQP não conecta](#2-consumidor-amqp-não-conecta)
3. [Kyma: CrashLoopBackOff ou readiness falhando](#3-kyma-crashloopbackoff-ou-readiness-falhando)
4. [Redis e circuit breaker](#4-redis-e-circuit-breaker)
5. [RAG sem contexto ou `/diagnose` com 500 por Qdrant](#5-rag-sem-contexto-ou-diagnose-com-500-por-qdrant)
6. [LLM: autenticação ou `PolicyViolationError`](#6-llm-autenticação-ou-policyviolationerror)
7. [Busca web não acontece](#7-busca-web-não-acontece)
8. [Frontend: 401 ou tela de login em loop](#8-frontend-401-ou-tela-de-login-em-loop)
9. [Build da imagem e `python-qpid-proton`](#9-build-da-imagem-e-python-qpid-proton)
10. [GraphRAG: Neo4j inacessível](#10-graphrag-neo4j-inacessível)
11. [Ambiente em containers (`scripts/start-docker.sh`)](#11-ambiente-em-containers-scriptsstart-dockersh)
12. [Kubernetes local (`scripts/k3d-validate.sh`)](#12-kubernetes-local-scriptsk3d-validatesh)
13. [Idioma: tela ou diagnóstico no idioma errado](#13-idioma-tela-ou-diagnóstico-no-idioma-errado)

---

## 1. A API não sobe

```bash
# Configuração efetiva (sem segredos: confira só os nomes e os modos)
uv run python -c "from app.config import settings; print(settings.llm_provider, settings.qdrant_url, settings.require_auth)"
```

| Mensagem no boot | Causa e correção |
|---|---|
| `ValidationError` do pydantic | Valor fora do domínio. Exemplos: `LLM_PROVIDER` aceita `ollama`, `openai` e `azure_openai`; `DATA_SOVEREIGNTY_MODE` aceita `strict` e `cloud_with_dlp`; `EMBEDDING_BACKEND` aceita `ollama` e `fastembed`. Booleanos são `true`/`false`. |
| Recusa subir por chave ausente | Com `REQUIRE_AUTH=true`, `API_KEY`, `A2A_API_KEY` e `EVENT_MESH_API_KEY` precisam estar definidas. Sem `REQUIRE_AUTH`, a chave vazia é gerada no boot e só aparece no log. |
| `ConfigurationError` sobre a chave de evidência | Com `DATABASE_URL` preenchida, `LLM_CREDENTIALS_MASTER_KEY` é obrigatória (DA-60). |
| Variável "ignorada" | O pydantic **ignora** nomes que não são campos do `Settings`. Confira o nome exato em `packages/core/src/app/config.py` ou no `.env.example`. A conexão com o Qdrant é por `QDRANT_URL` (URL completa), e não existe variável de porta separada. |
| `.env` com BOM ou CRLF | `sed -i 's/\r//' .env` |

## 2. Consumidor AMQP não conecta

O consumidor (DA-32/40) só sobe com `AMQP_ENABLED=true`. As variáveis usam o
prefixo `AMQP_`: `AMQP_HOST`, `AMQP_PORT` (default 5671, TLS),
`AMQP_USERNAME`, `AMQP_PASSWORD` e `AMQP_QUEUE`.

| Sintoma | Causa e correção |
|---|---|
| Nenhuma mensagem consumida | Confira `AMQP_QUEUE` e as permissões do usuário no broker (Solace/Event Mesh). |
| Mensagem vai para a DMQ | Depois de `AMQP_MAX_REDELIVERIES` entregas com falha, o consumidor rejeita a mensagem. Envelope inválido (sem `specversion`, `id` ou `source`, CloudEvents 1.0) é rejeitado na hora. |
| Diagnósticos lentos travam o consumo | Com `REDIS_URL`, o consumidor só enfileira no RQ e o worker diagnostica. Sem Redis, usa um pool de threads no processo da API. |
| Erro de SSL | O `python-qpid-proton` precisa ter sido compilado com SSL. O build da imagem verifica isso (seção 9). |

Não verificado neste projeto contra um broker real; os testes simulam o
reactor do Proton.

## 3. Kyma: CrashLoopBackOff ou readiness falhando

```bash
kubectl logs -l app=integration-incident-copilot --previous
kubectl describe pod <pod>
```

**As duas probes têm papéis diferentes. Não as troque.**

| Probe | Caminho | O que responde |
|---|---|---|
| `livenessProbe` | `/health` | o processo está vivo |
| `readinessProbe` | `/ready` | as dependências respondem; devolve 503 quando degradado, e o pod sai do balanceamento |

| Causa | Correção |
|---|---|
| `/ready` em 503 | Sem credencial, a resposta é só o status. Com `X-API-Key`, o detalhe mostra qual serviço está `degraded` (Qdrant, Ollama, Redis, Neo4j). |
| Secret não aplicado | Crie o Secret a partir de `deploy/kyma/secret.example.yaml` antes do Deployment. |
| `ImagePullBackOff` | O registry e a tag em `deploy/kyma/deployment.yaml` precisam bater com a imagem publicada. |

## 4. Redis e circuit breaker

Sem `REDIS_URL`:

- o circuit breaker, a idempotência de eventos e o task store A2A ficam **em
  memória, por processo**;
- com mais de uma réplica, cada pod tem o próprio estado.

O boot avisa isso no log.

| Sintoma | Causa e correção |
|---|---|
| Circuito de um conector abre e não fecha | Ele abre só por indisponibilidade (5xx, 429, rede) e fecha depois do cooldown e de um sucesso. 401/403 **não** abrem o circuito: credencial errada aparece como erro do conector, não como circuito aberto. |
| `ConnectionError` do Redis | Confira com `redis-cli -u "$REDIS_URL" ping`. A aplicação tenta reconectar a cada 30 s e, enquanto isso, usa o estado em memória. |

## 5. RAG sem contexto ou `/diagnose` com 500 por Qdrant

```bash
uv run python -c "
from qdrant_client import QdrantClient
from app.config import settings
from app.rag.retriever import COLLECTIONS
c = QdrantClient(url=settings.qdrant_url)
for nome in COLLECTIONS.values():
    try: print(nome, c.get_collection(nome).points_count)
    except Exception as e: print(nome, 'ausente:', type(e).__name__)
"
```

| Causa | Correção |
|---|---|
| Collection vazia | `uv run python -m app.rag.ingest --target incidents`. Use `--target reference` para o acervo de referência e `--target all` para os dois. |
| **Qdrant fora do ar** | Consulte `/ready` e os logs. DA-65 trata `ResponseHandlingException` e `UnexpectedResponse` nas consultas do retriever, devolvendo lista vazia. O teste simula a consulta com embeddings substituídos. O 500 observado em 07/10/2026 é histórico. No ensaio ASGI com conexão recusada e embeddings sintéticos, readiness respondeu 503 e a regra de IDoc respondeu 200. Consulte a [matriz](TRACEABILITY.md) para precondições e limites. |
| Embedding diferente do usado na ingestão | O retriever confere a identidade do embedding (DA-45). Reingira com o mesmo `EMBEDDING_BACKEND`/`EMBEDDING_MODEL`. Desde a validação de 2026-10-07, `EMBEDDING_BACKEND` no `.env` passa a valer: antes só valia como variável exportada no shell. |
| Fallback da referência não acontece | Confira `REFERENCE_LIBRARY_FALLBACK_ENABLED`. O deploy Kyma vem com `false` (M-24). |

## 6. LLM: autenticação ou `PolicyViolationError`

| Sintoma | Causa e correção |
|---|---|
| 401/403 do provider | Atualize `OPENAI_API_KEY` ou `AZURE_OPENAI_API_KEY`. O endpoint Azure (`AZURE_OPENAI_ENDPOINT`) vai sem barra no fim. |
| `PolicyViolationError: nenhum provider permitido` (DA-43) | Dado `confidential` (o default sem conector real) só vai para origem local ou para uma liberada. Liberar cloud exige **as duas coisas**: `DATA_SOVEREIGNTY_MODE=cloud_with_dlp` e a origem em `CONFIDENTIAL_ALLOWED_ORIGINS`. A política efetiva aparece em `GET /llm/policy`. |
| Ollama não responde | O host vem de `OLLAMA_HOST` (default `http://127.0.0.1:11434`). Dentro do container, use o `host.docker.internal` que o compose injeta. |
| Timeout | `DIAGNOSIS_TIMEOUT_SECONDS` (default 180) limita o diagnóstico inteiro; modelos grandes no Ollama podem precisar de mais. |

## 7. Busca web não acontece

A busca web é *fail-closed* (DA-57). Ela só acontece quando **todas** estas
condições valem:

1. `WEB_SEARCH_ENABLED=true`;
2. `WEB_SEARCH_POLICY` diferente de `disabled`;
3. com `public_only`, o incidente é classificado como `public`;
4. existe uma linha **habilitada** em `web_search_sources` para o
   `interface_type` (tela `/admin/web-search`). Sem `DATABASE_URL`, não há
   linha e, portanto, não há busca.

A consulta passa por `packages/core/src/app/agent/nodes.py::_sanitize_web_search_query`, que
redige URLs, números de IDoc, GUIDs e tokens e trunca o texto. O DuckDuckGo
limita por IP; falha da busca é logada e vira ausência de resultado, não erro do diagnóstico.

## 8. Frontend: 401 ou tela de login em loop

A UI usa **login de sessão** (DA-54): `POST /auth/login` emite um cookie
HttpOnly, que o navegador reenvia sozinho. A UI não usa `X-API-Key`; a chave
é para integrações de máquina.

| Causa | Correção |
|---|---|
| Login sempre 401 | Os usuários vêm de `WEB_UI_USERS` no `.env` (bootstrap, formato `usuario:pbkdf2_sha256$…`) ou da tabela `web_users` com ativação concluída (DA-55). Sem nenhuma das duas fontes, o login fica **fechado** (fail-closed). |
| Cookie não volta | No dev, use o proxy do Vite (`npm run dev`), para manter a mesma origem. |
| 429 no login | `/auth/login` e as rotas de ativação aceitam 5 tentativas por minuto por cliente. |

## 9. Build da imagem e `python-qpid-proton`

O `Dockerfile` compila o `python-qpid-proton` no estágio de build (gcc,
cmake, `libssl-dev`, `libsasl2-dev`) e **reprova o build** se o módulo sair
sem SSL. O estágio final leva só as bibliotecas de runtime.

| Sintoma | Causa e correção |
|---|---|
| `proton com SSL` não aparece / assert falha | Falta `pkg-config` ou `libssl-dev` no builder. Não remova esses pacotes. |
| Build lento | O torch é a variante CPU (índice do PyTorch fixado no `pyproject.toml`). Use cache do BuildKit. |

## 10. GraphRAG: Neo4j inacessível

O GraphRAG é opcional e vem desligado (`GRAPH_RAG_ENABLED=false`). Sem ele,
o grafo é o linear e o RAG vetorial continua funcionando.

```bash
docker compose --profile graphrag up -d neo4j
# .env: GRAPH_RAG_ENABLED=true, NEO4J_URI=bolt://127.0.0.1:7687, NEO4J_PASSWORD=<senha>
uv run python -m app.rag.graph_store --init     # constraints, uma vez
```

O `NEO4J_AUTH` do container só vale na **primeira** inicialização do volume.
Trocar a senha no `.env` depois exige recriar o volume.

## 11. Ambiente em containers (`scripts/start-docker.sh`)

Validado de ponta a ponta em 2026-10-07: imagem construída, com Qdrant,
Postgres, Grafana e API.

| Sintoma | Causa e correção |
|---|---|
| Para no passo 1 pedindo senhas | O compose exige `POSTGRES_PASSWORD`, `GRAFANA_PASSWORD` e `NEO4J_PASSWORD` mesmo sem o perfil correspondente. |
| "Migrações falharam" | O script para de propósito: subir a API com o schema velho seria pior. Leia o erro acima da mensagem. |
| `PermissionError: '.env'` no container | O container lê o `.env` como uid 1000. Com `chmod 600` e outro dono, ele não consegue ler; use `chmod 644` ou ajuste o dono. |
| Ingestão tenta o Ollama sem ele instalado | Defina `EMBEDDING_BACKEND=fastembed` no `.env`. |
| Container tenta `127.0.0.1` para o banco | No modo container, o compose injeta `postgres:5432`. Para um banco externo, use `CONTAINER_DATABASE_URL`, não `DATABASE_URL`. |

### 11.1. Diagnóstico detalhado do Docker Compose

Tabela consolidada do antigo guia de deploy. O procedimento está no
[cenário C de implantação](DEPLOYMENT.md#cenário-c--tudo-em-container-docker-compose).

| Sintoma | Causa | Fix |
|---|---|---|
| `port is already allocated` (6333) | Outro Qdrant já usa a porta (ex: stack pessoal de dev) | Definir `QDRANT_HOST_PORT` no `.env` (ex: `QDRANT_HOST_PORT=6335`) — o `docker-compose.yml` já suporta via `${QDRANT_HOST_PORT:-6333}` |
| `address already in use` (11434) | Ollama nativo já rodando | Ver cenário C.4 de [implantação](DEPLOYMENT.md) |
| `ConnectionError: Failed to connect to Ollama` dentro do container | `OLLAMA_HOST` errado, ou Ollama nativo só em `127.0.0.1` | Ver estratégia de LLM/Ollama no cenário C.4 de [implantação](DEPLOYMENT.md) |
| Container `api` reinicia sozinho com erro de DNS/`python-discovery` | `uv run` tentando sync sem rede | Imagens anteriores à DA-24 usavam `uv run` no startup; reconstrua a imagem ou use `.venv/bin/uvicorn` diretamente no comando do serviço |
| `401 Unauthorized` em `/diagnose` ou `/a2a` | Header `X-API-Key`/`X-A2A-Api-Key` ausente ou errado (DA-18: chave sempre exigida, gerada automaticamente se não configurada) | Ver a chave gerada no log de startup (`docker logs ... \| grep API_KEY`), ou configure `API_KEY`/`A2A_API_KEY` no `.env` |
| `429 Too Many Requests` em `/diagnose`, `/a2a`, `/events/incident` ou `/admin` mesmo depois de corrigir a chave | O IP errou a chave `AUTH_FAILURES_PER_MINUTE` vezes (default 10) na janela de 60 s (`packages/core/src/app/auth_guard.py`, SEC-03) | Esperar o minuto virar; atrás de proxy, conferir `FORWARDED_ALLOW_IPS` (ver [RATE_LIMITING.md](RATE_LIMITING.md)) |
| `required variable POSTGRES_PASSWORD is missing a value` (ou `GRAFANA_PASSWORD`/`NEO4J_PASSWORD`) em qualquer `docker compose` | Senhas comentadas no `.env.example`; o Compose interpola os `:?` de todos os perfis | Ver preparação do ambiente no cenário C.1 de [implantação](DEPLOYMENT.md) |
| `DATABASE_URL configurada sem LLM_CREDENTIALS_MASTER_KEY valida` no startup da API | O compose sempre injeta `DATABASE_URL`; a evidência é cifrada (DA-60) | Ver preparação do ambiente no cenário C.1 de [implantação](DEPLOYMENT.md) |
| `401 Unauthorized` em `/events/incident` | Header `X-Event-Mesh-Api-Key` ausente/errado, ou reusando `X-API-Key` por engano (DA-23: chave dedicada, não compartilhada com `/diagnose`/`/a2a`) | Ver a chave gerada no log de startup, ou configure `EVENT_MESH_API_KEY` no `.env` |
| `422 Unprocessable Content` em `/events/incident` | Campo `type` diferente de `com.sap.integration.incident.detected.v1` (DA-23: único tipo reconhecido hoje), ou falta `specversion`/`id`/`source` (CloudEvents 1.0) | Ajustar o payload; o corpo do 422 indica o campo (`loc`) sem ecoar o valor enviado |
| `307 Temporary Redirect` em `POST /mcp` | Faltou a barra final - `app.mount()` do Starlette redireciona `/mcp` → `/mcp/` antes de checar autenticação (comportamento padrão, não é bug do MCP) | Chame `/mcp/` (com barra final) diretamente, ou configure o cliente MCP para seguir redirects |
| `RuntimeError: Directory 'static/dist/assets' does not exist` | Frontend não buildado / não copiado para a imagem | Ver build no cenário C.2 de [implantação](DEPLOYMENT.md) |
| `Collection 'sap_incident_docs' doesn't exist` | Qdrant do compose está vazio (esperado em ambiente novo) | Ver ingestão no cenário C.6 de [implantação](DEPLOYMENT.md) |
| `Collection 'sap_reference_library' doesn't exist` (500 em `/diagnose`) | Até esta correção, o fallback de `_retrieve_unified` não capturava o 404 (`UnexpectedResponse`) do Qdrant | Corrigido em `packages/core/src/app/rag/retriever.py` (fallback é ignorado com WARNING). Em imagens antigas: criar a collection vazia — `curl -X PUT localhost:${QDRANT_HOST_PORT:-6333}/collections/sap_reference_library -H 'Content-Type: application/json' -d '{"vectors":{"size":768,"distance":"Cosine"}}'` |
| `container qdrant/ollama is unhealthy`, log com `exec: "curl": executable file not found` | As imagens oficiais do Qdrant e do Ollama não incluem `curl`/`wget` | Healthchecks usam `/dev/tcp` (Qdrant) e `ollama list` (Ollama) no `docker-compose.yml` |
| `dependency failed to start: container ...-ollama-1 is unhealthy` | Stack antigo com `api`/`worker` dependendo do Ollama em container | O Ollama do host é o padrão; o container `ollama` só sobe com `--profile container-ollama` |
| `401` mesmo com `API_KEY` no `.env` | A variável não chega ao container (precisa estar em `x-common-env`), ou há linhas `API_KEY=` duplicadas/vazias no `.env`, ou a chave foi colada na linha anterior (`.env` sem quebra de linha final) | `docker compose exec api env \| grep ^API_KEY` deve mostrar a chave; `grep -n ^API_KEY= .env` deve mostrar uma única linha |
| `"/frontend/dist": not found` no build | O Vite gera em `../static/dist` (`outDir`), ou seja, `/static/dist` no estágio `frontend-build` | Dockerfile usa `COPY --from=frontend-build /static/dist static/dist` |
| `CONTAINER_DATABASE_URL` com `@localhost` falha dentro do container | `localhost` é o próprio container. O `DATABASE_URL` do `.env` não chega ao container: `x-common-env` define `DATABASE_URL` (variável de ambiente vence o `.env` no Pydantic Settings) | Deixar `CONTAINER_DATABASE_URL` vazio (usa `@postgres:5432`, com `--profile observability`) ou apontar para um host alcançável pelo container. Não há como desligar o Postgres no modo container: o default sempre aponta para `postgres` |
| Variável de `.env` com `$` interpretada como interpolação do Compose (warning `variable is not set`) | `$` literal em segredo (ex: `CAP_CLIENT_SECRET`) | Escapar como `$$` no `.env` |

## 12. Kubernetes local (`scripts/k3d-validate.sh`)

Validado em 2026-10-18 (k3d v5.9.0, k3s v1.35). Passo a passo completo em
[`TUTORIAL_K3D_KUBERNETES_LOCAL.md`](TUTORIAL_K3D_KUBERNETES_LOCAL.md).

| Sintoma | Causa e correção |
|---|---|
| `'k3d' nao encontrado no PATH` | Instale o k3d (`curl -s https://raw.githubusercontent.com/k3d-io/k3d/main/install.sh \| bash`) e o `kubectl`. |
| Ingest no Pod falha com `PermissionError` em `/app/data` | Imagem anterior à correção do `Dockerfile` (`/app/data` com dono root). Reconstrua: rode o script sem `--skip-build`. |
| Pod novo com `/ready` 503 e worker em `CrashLoopBackOff`, Pod antigo saudável | Senha do Redis divergente entre Secret e Redis em execução. `kubectl -n integration-incident-copilot rollout restart deployment/redis`. |
| `/ready` 503 com `ollama` degradado | Ollama ouvindo só em `127.0.0.1`. Configure `OLLAMA_HOST=0.0.0.0` no serviço do Ollama. |
| Rollout parado em "old replicas are pending termination" | O Pod novo não fica pronto. O script lista eventos e logs dos Pods não prontos; leia o corpo do `/ready`. |

## 13. Idioma: tela ou diagnóstico no idioma errado

DA-73 (telas) e DA-74 (conteúdo).

| Sintoma | Causa e correção |
|---|---|
| A tela abre em inglês, mas o navegador está em português | O cookie `iic_locale` vence o navegador. Troque no seletor ou apague o cookie. `?lng=pt-BR` força o idioma na URL. |
| Tela em inglês e diagnóstico em português | Diagnóstico feito antes de trocar o idioma (o já exibido não muda; rode de novo), ou cliente da API sem o campo `locale` (sem ele, o conteúdo sai em `pt-BR`). |
| `/diagnose` responde 422 com `locale nao suportado` | O conteúdo existe em `pt-BR` e `en`. Tags do navegador como `en-US` e `pt-PT` são aceitas; outros idiomas não. |
| Texto entre `⟦ ⟧` na tela | Pseudo-locale de revisão (`?lng=xx`). Troque o idioma no seletor. |
| Gate `prompt_digest_measured` com aviso sobre o prompt `en` | O digest `en` não está em `locales.en` (ou mudou depois da medição). Meça e regrave conforme [`CUSTOMIZACAO.md`](CUSTOMIZACAO.md) ("Idioma das interfaces"). |
| Gate `content_i18n` reprova depois de uma regra nova | A categoria nova precisa de `rules.<categoria>` (causa e passos) em `packages/core/src/app/i18n/locales/content.en.json`. |
| E-mail de ativação no idioma errado | Sai no idioma da Admin UI de quem cadastrou (ou no `locale` do cadastro). Usuários anteriores à migration 021 recebem em pt-BR. |

## Não resolveu?

Colete os logs (`docker compose logs api` ou `kubectl logs <pod>`) e a saída
de `GET /ready` com `X-API-Key`. Num erro 500, procure no log o `error_id`
que veio na resposta: ele marca a linha com o stack trace.

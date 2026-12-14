# CLAUDE.md — Integration Incident Copilot

> **Propriedade atual:** core, core-ui e operações são mantidos e publicados em
> [Copilot Platform](https://github.com/marcos-slima/copilot-platform).
> Este checkout preserva o snapshot do monorepo para compatibilidade.
> Veja a [matriz de responsabilidades](docs/REPOSITORY_OWNERSHIP.md).

Contexto de trabalho para o Claude Code CLI. Leia antes de qualquer edição.

---

## O que é este projeto

Assistente de IA para diagnóstico de incidentes de integração empresarial.
Multi-vendor por design: SAP (OData, RFC, CPI, BTP) é um conector entre
vários — ServiceNow, Salesforce, Workday, Ariba, CAP, APIManagement.
Produto de Marcos Lima (SAP Architect → AI Architect).

---

## Stack

| Camada | Tecnologia |
|---|---|
| API | FastAPI + Pydantic |
| Orquestração | LangGraph (`packages/core/src/app/agent/graph.py`) |
| LLM | Ollama local (default) → OpenAI / Azure como fallback (DA-20/26) |
| Modelo canônico | `qwen3.6:35b-a3b` (35B MoE, 128k ctx) — default em `packages/core/src/app/config.py`, `.env.example`, `docker-compose.yml` e no promptfoo (troca em 2026-10-13; o anterior, `qwen3-coder-next:latest`, segue registrado em DA-4/8 + DA-12 como histórico). **Ressalva (validação 2026-10-07, M-21):** casos resolvidos pelo rule engine não medem o LLM (`metadata.path` no YAML); baseline oficial gravado em `data/eval/promptfoo_baseline.json` (17/17 total; 12/12 LLM-only) |
| RAG | LangChain + Qdrant (hybrid dense+sparse BM25, fusão RRF) |
| Reranker | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (benchmark DA-29; não usar ms-marco-L6) |
| GraphRAG | Neo4j (`packages/core/src/app/rag/graph_store.py`), opt-in via `GRAPH_RAG_ENABLED=true` |
| Observabilidade | Langfuse (opcional; tracing completo quando `LANGFUSE_*` configurado) |
| Gerenciador | `uv` — **não usar pip/poetry diretamente** |
| Testes | pytest + pytest-asyncio (modo strict) |
| Linting | ruff + ruff-format (pre-commit automático) |

---

## Ambiente local

```bash
# Ativar venv em qualquer shell
PATH="$PWD/.venv/bin:$PATH"

# Rodar testes unitários (sem infra)
uv run pytest tests/ -m "not integration" -v

# Rodar testes de integração (precisa Ollama + Qdrant rodando)
uv run pytest tests/ -v

# Servidor de desenvolvimento
uv run uvicorn app.main:app --reload

# Ingestão de documentos
uv run python -m app.rag.ingest --target incidents --reset
```

**Infraestrutura local** — tudo vem do `docker-compose.yml` **deste repo**.
Não há diretório de infra externo; um stack pessoal que existiu foi
removido e o compose passou a ser a única fonte:

```bash
docker compose --profile observability up -d qdrant postgres grafana redis
docker compose --profile graphrag up -d neo4j      # opt-in
```

- Qdrant → `localhost:6333` (ou `:6335` se `QDRANT_HOST_PORT` no `.env`)
- Postgres → `localhost:5432` (perfil `observability`)
- Neo4j → `localhost:7474` (perfil `graphrag`, opt-in)
- Grafana → `localhost:3002` (perfil `observability`)
- Ollama → `localhost:11434` — **nativo**, `/usr/local/bin/ollama`, não em
  container. O serviço `ollama` do compose existe (perfil
  `container-ollama`) mas é opt-in; o compose aponta para o host via
  `host.docker.internal`.

> **`.env` é por modo, e o erro é fácil.** Os dois modos usam o mesmo
> compose; muda só onde o processo Python roda. No modo **nativo** o `.env`
> precisa de hosts de loopback — `DATABASE_URL=…@127.0.0.1:5432/iic` — e
> `postgres` **não resolve na máquina** (é nome de serviço na rede do
> compose). No modo **container** é o inverso: o compose injeta `postgres`,
> `qdrant` e `neo4j` por default em `x-common-env`, então apontar o `.env`
> para `127.0.0.1` quebra o container. Para apontar o container a um banco
> externo, use `CONTAINER_DATABASE_URL` / `CONTAINER_NEO4J_URI`, que não
> colidem com as variáveis do modo nativo.
>
> O `NEO4J_URI`/`NEO4J_USER`/`NEO4J_PASSWORD` faltavam do `x-common-env`
> até este estado: o serviço `neo4j` existia no perfil `graphrag` mas a API
> nunca recebia as credenciais, então o GraphRAG não tinha como alcançar o
> banco nem no modo container.
>
> `NEO4J_AUTH` do Neo4j só vale na **primeira inicialização** do volume.
> Trocar a senha no `.env` depois não troca a senha do banco — precisa
> remover o volume `integration-incident-copilot_neo4j_data`. Sem
> `NEO4J_PASSWORD` no `.env`, o serviço sobe com o placeholder
> `neo4j/REQUIRED_SET_IN_ENV` e falha em `verify_connectivity()`.
>
> **`GRAPH_RAG_ENABLED=false` é o default** (`packages/core/src/app/config.py`) e é a flag
> real — o `CLAUDE.md` antigo citava uma flag USE_GRAPH_RAG, que não existe.
>
> **Dois Qdrant podem coexistir na mesma máquina.** O compose deste repo
> publica em `${QDRANT_HOST_PORT:-6333}`. Se outro stack (ou um Qdrant
> standalone) já usar a `6333`, defina `QDRANT_HOST_PORT=6335` — é o que
> o `.env` local faz, e é por isso que `scripts/debug_matched_source.py`
> existia com `6335` fixado. O acervo grande (`sap_reference_library`) fica no Qdrant do outro stack, não neste repo;
> o tamanho real fica em `data/index_manifest.json` (gerado pelo ingest, validação 2026-10-07, M-23) —
> os números antigos (~767k, 28.962, 100.805) eram incompatíveis entre si.
>
> armadilha correlata: `.ingest_state_reference.json` em `data/` é **um arquivo por
> target, sem URL dentro** (chave = `hash:filename`, `packages/core/src/app/rag/ingest.py:167`).
> Ele marca "já processado" sem registrar *onde*. Rodar a ingestão contra
> um Qdrant e depois contra outro faz o segundo run **pular tudo** e o
> destino ficar sem os 22 GB esperados — sem erro. Trocar de destino exige
> `--reset-state` **e** gravar o estado contra a URL pretendida.

### MCP para agentes de IA (DA-19)

O servidor MCP é **Streamable HTTP**, montado em `/mcp` dentro do app
FastAPI — não é um processo stdio separado. Ele exige o mesmo `X-API-Key`
de `/diagnose` (DA-18) via `RequireApiKeyMiddleware`.

Consequência prática: `settings.api_key` é **gerada aleatoriamente no
startup** quando está vazia (`packages/core/src/app/main.py::_ensure_api_keys_configured`).
Para um cliente MCP conseguir autenticar, `API_KEY` precisa estar
**fixada no `.env`** (ver `.env.example:120`).

Configuração por ferramenta:

| Ferramenta | Arquivo | Dialeto |
|---|---|---|
| Claude Code | `.mcp.json` | `type: http` + `${API_KEY}` |
| OpenCode | `opencode.json` | `type: remote` + `{env:API_KEY}` |
| Codex | `~/.codex/config.toml` | `[mcp_servers.copilot-mcp]` (global) |

Depois de editar qualquer um desses, **reinicie** a ferramenta — config MCP
não é hot-reload.

Requisito: `uv run uvicorn app.main:app` no ar, senão o cliente falha ao
conectar.

---

## Regras de commit (OBRIGATÓRIO)

```bash
# Pre-commit hooks: ruff, ruff-format, gitleaks, trim-whitespace
# O PATH precisa incluir o .venv para o hook encontrar ruff:
PATH="$PWD/.venv/bin:$PATH" git commit -m "..."
```

Se o hook rodar ruff e reformatar arquivos → `git add` novamente + re-commit.

**Nunca usar** valores com prefixo `sk-` em testes (dispara gitleaks).
**Nunca usar** nomes de campo como `api_key` ou `generic-api-key` em valores de teste.

---

## Estrutura de pastas relevantes

> **Monorepo (DA-94/DA-95).** `packages/core/src/app/` é o core compartilhado **e** o backend
> do IIC. O produto **DF-e Copilot** fica em `packages/dfe/` (pacote
> `dfe_copilot`, shell de UI em `packages/dfe/frontend`, testes e docs
> próprios) e só toca o core por `app.sdk` (e pelo protocolo
> `packages/core/src/app/agent/domain_plugins.py::DomainPlugin`). UI: npm workspaces na raiz,
> com `packages/core-ui` (`@copilot/core-ui`, sem produto), `frontend/` (shell
> do IIC) e `packages/dfe/frontend` (shell do DF-e). As fronteiras ficam em
> `architecture/boundaries.toml` e são verificadas pelo gate `import_boundaries`.
> Não use `npm` dentro de um shell isolado: rode `npm ci` na raiz.
> Documentação do DF-e: repositório canônico https://github.com/marcos-slima/fiscal-incident-support-copilot.

```
packages/core/src/app/
  agent/
    graph.py        # Grafo LangGraph + run_diagnosis() — ponto de entrada
    prompts.py      # DA-53: artefato de prompt (version+digest); fonte
                    # única de persona, template e instrução de saída
    nodes.py        # Todos os nodes: connector, retrieve, diagnose, report
                    # + _assemble_evidence(), _apply_confidence_guardrails()
    rules.py        # DA-33: Rule Engine determinístico (22 regras: KNOWN_ERROR_RULES)
    escalation.py   # DA-44: sinal determinístico de escalonamento (3 tiers)
    supervisor.py   # DA-22: classifica domínio (sap/saas/generic) sem LLM
    state.py        # CopilotState (TypedDict)
  llm/
    factory.py      # DA-20: Hybrid Inference (Ollama → cloud fallback)
    gateway.py      # DA-26: AI Gateway (policy + circuit breaker + budget)
  admin/            # DA-46/47/48/49/50: registro de modelos + credenciais
                    # Fernet + metering real + catálogo de sistemas
                    # integrados (DA-49) + correlação de incidentes
                    # (correlation.py, DA-50); UI Jinja2 em /admin
                    # (models, usage, systems, incidents) + API /admin/api/*
  sdk/              # DA-95: superficie publica do core para produtos
                    # (__init__.py) + apoio de teste (testing.py)
  mcp/
    server.py       # DA-19: servidor MCP
    policy.py       # DA-27: Capability Registry (FAIL-CLOSED por default)
    skill_registry.py # DA-63: lê packages/core/data/skills/*.yaml (parser único de policy,
                    # supervisor e gate connector_reachable)
  contracts/        # DA-52: drift de contrato SAP
    model.py        # Contrato normalizado + fingerprint canônico
    odata.py        # Parser EDMX ($metadata) → contrato
    diff.py         # Severidade fechada: breaking/additive/cosmetic
    baseline.py     # ORM SystemContract (append-only, sem FK)
    observe.py      # probe → diff → baseline → CloudEvent
  rag/
    retriever.py    # RAG híbrido + reranker
    graph_store.py  # GraphRAG (Neo4j)
    ingest.py       # Indexação de documentos
  evaluation/
    gates.py        # DA-51: checks determinísticos de qualidade (sem LLM/infra)
    coverage.py     # DA-58: cálculo do mapa produto SAP × mecanismo
                    # (3 níveis; `unknown` ≠ `none`) — sem import de `app.*`
                    # pesado, para o gate continuar leve
  events/
    consumer.py     # DA-23: webhook CloudEvents → run_diagnosis()
  a2a/              # DA-14: Agent2Agent (JSON-RPC 2.0)
  auth.py           # DA-54: sessão da UI (login/cookie HMAC + logout/
                    # session) e DA-55: rotas públicas de ativação
                    # (/auth/verify/email, /auth/verify/phone); o login
                    # verifica .env (bootstrap) → banco (web_users ativos)
  connectors/       # 10 conectores: odata, rfc, servicenow, salesforce,
                    # workday, ariba, successfactors, cap, apimanagement,
                    # po (DA-56, SAP PO/PI on-premise)
  webusers.py       # DA-55: domínio de usuários da UI — token de e-mail
                    # (HMAC, namespace próprio), código de telefone (só o
                    # hash guardado, único-uso), status pending_email →
                    # pending_phone → active, entrega out-of-band
                    # (adaptador deliver_email/deliver_sms para SMTP/SMS)
  config.py         # Pydantic Settings — fonte única de verdade para config
  main.py           # FastAPI app, rotas, lifespan

tests/              # suite unitária + integração; o número exato muda a cada
                    # commit, então não é declarado aqui — rode
                    # `uv run pytest tests/ -m "not integration"` para o total atual.
                    # 9 deles são e2e da DA-52 e só rodam com
                    # IIC_TEST_DATABASE_URL + Postgres (job CI
                    # migrations_and_dashboards)
data/
  sample_docs/      # Base de conhecimento RAG (arquivos .md)
  eval/             # Dataset de avaliação RAG + resultados benchmark
                    # + baseline do promptfoo (DA-51), versionados
  sap_products.yaml      # DA-58: 27 linhas × 9 mecanismos (dado do mapa)
  connector_coverage.yaml # DA-58: conector -> produto + mecanismos exercitados
  skills/           # DA-63: skills declarativas (contrato de capability +
                    # interface_type -> domínio); copiado para a imagem
scripts/            # benchmark_rerankers.py, generate_reports.py,
                    # validate_dashboards.py (45 queries Grafana vs Postgres real),
                    # coverage_map.py (DA-58: gera docs/COVERAGE_MAP.md),
                    # graph_diagram.py (gera o grafo Mermaid de ARCHITECTURE.md e README.md),
                    # quality_gate.py (DA-51)
docs/               # índice em docs/README.md; ARCHITECTURE.md, DECISOES_DE_ARQUITETURA.md, GETTING_STARTED.md,
                    # TUTORIAL_ARQUETURA_DEBUG.md, TROUBLESHOOTING.md,
                    # QUALITY_GATES.md, COVERAGE_MAP.md (DA-58, GERADO),
                    # CASOS_DE_USO.md (cenários medidos por testes), CONNECTORS.md
.vscode/
  launch.json       # 14 configurações de debug prontas (graph, pytest, uvicorn)
```

---

## Decisões de Arquitetura (DAs) — resumo

> Para detalhes completos: `docs/DECISOES_DE_ARQUITETURA.md` (índice + prosa de cada DA; até 2026-10-07 ficava no `README.md`).

| DA | O que é | Onde vive |
|---|---|---|
| DA-1 | RAG top-1 (evita mistura de contexto) | `retriever.py` |
| DA-2 | `seed=42` obrigatório para determinismo Ollama | `factory.py` |
| DA-3 | Guardrails em código, não em prompt | `nodes.py::_apply_confidence_guardrails()` |
| DA-4/8 | Comparações de modelo via promptfoo: `qwen2.5-coder:32b` ganhou do `qwen3:30b-a3b` (DA-4) e do `qwen3.6:35b-a3b` (DA-8); trocado por `qwen3-coder-next:latest` na Fase 12 (paridade 10/10) | `config.py::llm_model` |
| DA-12 | Troca final do modelo canônico para `qwen3-coder-next:latest` (MoE 80B/3B, 262K ctx) — empate técnico 10/10 com `qwen2.5-coder:32b` no promptfoo, decidida por roadmap (commit `0222b79`, sem prefixo de DA: por isso ficou anos sem registro). Substituído em 2026-10-13 por `qwen3.6:35b-a3b` (DA-92) | `config.py::llm_model` + `README` |
| DA-32 | Consumidor AMQP 1.0 assíncrono para Solace Cloud / SAP Event Mesh (corrigido pela DA-40) | `events/amqp_consumer.py` |
| DA-34 | Conector SuccessFactors EC (OAuth2 Client Credentials + OData v2 PerPerson) | `connectors/successfactors_connector.py` |
| DA-35 | `/health` como readiness probe real (GET nos serviços) + expansão do catálogo Rule Engine | `main.py::_probe_infra_services` |
| DA-14 | Camada A2A (Agent2Agent) JSON-RPC 2.0 | `packages/core/src/app/a2a/` |
| DA-15 | Evidence/Trust Layer determinística | `nodes.py::_assemble_evidence()` |
| DA-16 | `is_grounded` via evidence_strength (nunca autoavaliação LLM) | `nodes.py` |
| DA-17 | Fallback para reference_library quando evidência fraca | `retriever.py` |
| DA-18 | Auth X-API-Key obrigatória em `/diagnose` e `/a2a` | `main.py` |
| DA-19 | Servidor MCP (capability catalog) | `packages/core/src/app/mcp/` |
| DA-20 | Hybrid Inference: Ollama local → cloud fallback | `llm/factory.py` |
| DA-21 | GraphRAG hardening: `(DriverError, TransientError)` vs `Neo4jError` | `rag/graph_store.py` |
| DA-22 | Multi-agent: supervisor → sap/saas/generic (sem LLM) | `agent/supervisor.py` + `graph.py` |
| DA-23 | Event Mesh via webhook CloudEvents → `run_diagnosis()` | `packages/core/src/app/events/consumer.py` |
| DA-24 | Deploy SAP BTP Kyma Runtime | `deploy/kyma/` |
| DA-25 | Evidence/Trust Layer v2 + threshold RAG pós-reranker | `retriever.py::_evidence_admission_score()` |
| DA-26 | AI Gateway v1: policy + circuit breaker + budget | `llm/gateway.py` |
| DA-27 | Capability Registry FAIL-CLOSED | `mcp/policy.py` |
| DA-28 | GraphRAG modelo `VERIFIED_AS` + endpoint `/incidents/{id}/verify` | `rag/graph_store.py` |
| DA-29 | Benchmark rerankers → mmarco-mMiniLMv2 vence (+7pp Hit@1) | `retriever.py::RERANKER_MODEL` |
| DA-30 | PII redaction ampliado + smart log truncation + backoff exponencial | `redaction.py` |
| DA-33 | Rule Engine determinístico (pré-filtro LLM; 22 regras em `KNOWN_ERROR_RULES`) | `agent/rules.py` |
| DA-38 | `EMBEDDING_BACKEND=fastembed` para o job de avaliação RAG no CI, que não tem Ollama | `rag/retriever.py` |
| DA-39 | Política de soberania de dados no AI Gateway (`strict` / `cloud_with_dlp`) | `config.py` + `llm/gateway.py` |
| DA-40 | Migração aiormq (AMQP 0.9.1) → python-qpid-proton (AMQP 1.0), com wrapper asyncio. Diagnóstico **fora do reactor** (RQ com `REDIS_URL`, senão `ThreadPoolExecutor`); disposition só na thread do reactor via `EventInjector`; `AMQP_MAX_REDELIVERIES` → REJECTED (DMQ); timer de parada (validação 2026-10-06) | `events/amqp_consumer.py` |
| DA-41 | Circuit breaker com backend Redis compartilhado (fallback em memória sem infra obrigatória) | `circuit_breaker.py` |
| DA-42 | Escala calibrada por sigmoid para o rerank score (nenhum consumer usa o score cru) | `rag/retriever.py` + `agent/escalation.py` |
| DA-43 | Soberania de dados por origin real, fail-closed | `llm/gateway.py` + `GET /llm/policy` |
| DA-44 | Sinal determinístico de escalonamento em 3 tiers (prep. tier 3) | `agent/escalation.py` |
| DA-45 | Universalidade de provider: rota auditada + capacidades por origin + identidade de embedding | `llm/routes.py`, `llm/capabilities.py`, `llm/origins.py`, `rag/embedding_guard.py` |
| DA-46 | Registro gerenciado de modelos/credenciais por ORIGEM (LLM_REGISTRY_DB, fail-closed) | `packages/core/src/app/admin/` (models, repository, runtime, routes, ui) |
| DA-47 | Credenciais cifradas em repouso com Fernet (master key no .env, nunca em runtime) | `packages/core/src/app/admin/crypto.py` |
| DA-48 | Metering de tokens REAIS (usage_metadata, não estimativa) persistido best-effort | `packages/core/src/app/llm/gateway.py` + `packages/core/src/app/admin/metering.py` |
| DA-49 | Catálogo de sistemas integrados (`integration_systems`) na superfície admin, `connector_type` = Literal do pipeline | `packages/core/src/app/admin/` (models, repository, routes, ui) + `alembic/004` |
| DA-50 | Correlação `incidents` ↔ catálogo por `system_key` (exato, vindo de `IncidentRequest.connector_source_system`) com fallback por `connector_type` e ambiguidade fail-closed; verificação persistida no SQL; tela `/admin/incidents` + dashboard `iic-systems` | `packages/core/src/app/admin/correlation.py`, `packages/core/src/app/agent/graph.py`, `packages/core/src/app/services/incident_recorder.py::record_verification`, `packages/core/src/app/admin/routes.py`, `scripts/validate_dashboards.py` |
| DA-51 | Quality gates: invariantes de avaliação verificadas por máquina (dataset/corpus, invariante DA-29, configs promptfoo, freshness das DAs candidatas) + **integridade da documentação** (fences, links, referências `packages/core/src/app/x.py::símbolo`) + **alcançabilidade de conectores** (registro → Literal do pipeline → supervisor, cada Literal conferido por separado) e **cobertura da matriz de validação** (todo conector registrado tem linha em `docs/ARCHITECTURE.md`, nenhuma órfã) + migrações e 45 queries no CI | `packages/core/src/app/evaluation/gates.py`, `scripts/quality_gate.py`, `.github/workflows/quality.yml`, `docs/QUALITY_GATES.md` |
| DA-52 | Detecção de drift de contrato SAP: probe `$metadata` (interface segregada `fetch_contract`), normalização+hash canônico, severidade fechada (breaking/additive; `cosmetic` reservado, não emitido), baseline append-only `system_contracts` (migration 005) e sinal via event mesh só em breaking | `packages/core/src/app/contracts/` (`model`, `odata`, `diff`, `baseline`, `observe`), `packages/core/src/app/connectors/odata_connector.py::fetch_contract`, `scripts/check_contract_drift.py` |
| DA-53 | Prompt de diagnóstico como artefato versionado: `PromptSpec` (version+digest) em módulo próprio, proveniência (`llm_model`/`prompt_version`/`prompt_digest`) na resposta, no relatório e em `incidents` (migration 006), e gate `prompt_digest_measured` amarra produção ao prompt medido | `packages/core/src/app/agent/prompts.py`, `packages/core/src/app/evaluation/gates.py::check_prompt_digest`, `data/eval/prompt_baseline.json` |
| DA-54 | Login de sessão para a UI web: `POST /auth/login` (usuário+senha → cookie HttpOnly assinado HMAC) como alternativa à `X-API-Key` em `/diagnose`; superfícies de máquina (MCP/A2A/events/admin) seguem só com chaves dedicadas | `packages/core/src/app/auth.py`, `packages/core/src/app/main.py`, `frontend/src/api/auth.ts` |
| DA-55 | Manutenção de usuários da UI pelo admin: tabela `web_users` (migration 007), ativação em duas etapas (token por e-mail enviado via `EMAIL_PROVIDER` — Mailpit/Resend —, código de telefone out-of-band até haver provedor de SMS), CRUD `/admin/api/users` + tela `/admin/users`; login verifica banco **e** `.env` (bootstrap nunca desliga) | `packages/core/src/app/webusers.py`, `packages/core/src/app/admin/` (models, routes, ui), `packages/core/src/app/auth.py` (`/auth/verify/*`, login env→banco), migration 007 |
| DA-56 | Conector SAP PO/PI on-premise (`POConnector`): Basic Auth nativo contra o Message Monitor `/mdt/api/1.0/facade`, OAuth2 opcional quando há API Management na frente, agnóstico ao padrão de exposição (informe a fachada em `PO_BASE_URL`); API **não pública** e nunca validada contra PO/PI real | `packages/core/src/app/connectors/po_connector.py`, `packages/core/src/app/config.py` (`po_*`), matriz em `docs/ARCHITECTURE.md` |
| DA-57 | Fontes de busca web viram configuração: `web_search_sources` (uma linha por `interface_type`) substitui os dois mapas literais de `packages/core/src/app/agent/nodes.py`; `WEB_SEARCH_POLICY=approved` passa a exigir linha habilitada — **fail-closed, sem fallback em código**. O gate `connector_reachable` ganha a **7ª superfície** (seed da migration 008) e a **8ª** (`<select name="connector_type">` de `packages/core/src/app/admin/templates/systems.html`, que omitia `successfactors` e `po` e fazia a correlação DA-50 cair no fallback) | `packages/core/src/app/admin/models.py` (`WebSearchSource`), `packages/core/src/app/admin/repository.py`, `packages/core/src/app/admin/routes.py` + `ui.py` (`/admin/api/web-search-sources`, `/admin/web-search`), `packages/core/src/app/services/web_search_sources.py`, `packages/core/src/app/agent/nodes.py` (`_web_search_allowed`), `packages/core/src/app/admin/templates/systems.html`, `alembic/versions/008_*.py`, `packages/core/src/app/evaluation/gates.py` |
| DA-58 | Mapa de cobertura produto SAP × mecanismo, **calculado** de dados versionados (27 linhas × 9 mecanismos) em vez de tabela mantida à mão: 3 níveis (`dedicated` / `generic` / `absent`) porque "cliente OData alcançaria" não é "conector de S/4HANA". Os dois eixos (capacidade do produto = afirmação sem fonte; cobertura do repo = fato verificável) são independentes, e `unknown` ≠ `none`. Gate `connector_coverage` reprova por **incoerência**, nunca por lacuna | `data/sap_products.yaml`, `data/connector_coverage.yaml`, `packages/core/src/app/evaluation/coverage.py`, `scripts/coverage_map.py`, `docs/COVERAGE_MAP.md`, `packages/core/src/app/evaluation/gates.py` |
| DA-59 | Conectores multi-vendor: fluxo completo do pipeline, padrão comum (`fetch(identifier) → ConnectorResult`), checklist de 9 superfícies ao adicionar conector (registry, 2 Literals, supervisor, CLI, `CONNECTOR_TYPES`, seed `web_search_sources`, formulário de sistemas, `connector_coverage.yaml`), e documento consolidado `docs/CONNECTORS.md` (reescrito em 2026-10-07; variáveis conferidas pelo gate `docs_env_vars`) | `packages/core/src/app/connectors/__init__.py`, `packages/core/src/app/models/models.py`, `packages/core/src/app/agent/supervisor.py`, `packages/core/src/app/agent/graph.py` (CLI), `packages/core/src/app/admin/templates/systems.html`, `packages/core/src/app/admin/models.py`, `data/connector_coverage.yaml`, `docs/CONNECTORS.md` |
| DA-60 | Criptografia em repouso de `evidence_json` com Fernet + redação de PII | `packages/core/src/app/admin/crypto.py`, `packages/core/src/app/main.py::_ensure_evidence_key_configured`, migration 009 |
| DA-61 | Taxonomia de erros SAP com TTL/RDFLib (SKOS para Rule Engine) | `packages/core/src/app/ontology/`, `packages/core/src/app/agent/ontology_loader.py` |
| DA-62 | Neo4j loader para SKOS taxonomy import (idempotent upsert, Cypher queries) | `packages/core/src/app/ontology/neo4j_loader.py` |
| DA-63 | Skills declarativas: cada skill é um artefato YAML em packages/core/data/skills/*.yaml com schema, versão e capability contract; supervisor deriva domain index do registry ao invés de hardcoded sets; CAPABILITY_REGISTRY carregado de YAML quando disponível | `packages/core/data/skills/`, `packages/core/src/app/mcp/skill_registry.py`, `packages/core/src/app/mcp/policy.py`, `packages/core/src/app/agent/supervisor.py` |
| DA-64 | Gap A4: `retrieve_node` lê `connector_data.error_code` com `getattr()` (`ConnectorResult` é dataclass); `ontology_inference`/`ontology_next_steps` declarados no `CopilotState`; nó `ontology_enrich` roda entre diagnóstico e `report` (antes ficava depois do `report`) | `packages/core/src/app/agent/nodes.py::retrieve_node`, `packages/core/src/app/agent/state.py`, `packages/core/src/app/agent/graph.py`, `tests/test_gap_a4_ontology_broken.py`, `tests/test_gap_a4_a1_wiring.py` |
| DA-65 | Degradação graciosa do RAG: quando Qdrant cai, `_retrieve_hybrid` e `_retrieve_dense_only` (packages/core/src/app/rag/retriever.py) retornam lista vazia (não propaga exceção) → rule engine ainda responde erros conhecidos; fluxo completo `/diagnose → run_diagnosis` pendente de teste de integração | `packages/core/src/app/rag/retriever.py::_retrieve_hybrid`, `packages/core/src/app/rag/retriever.py::_retrieve_dense_only`, `tests/test_da65_rag_degradation.py` |
| DA-66 | Policy Engine puro para roteamento LLM: extrai de `invoke_via_gateway` um Policy Engine com duas fases (elegibilidade rígida → scoring de preferências), decision auditável, `RoutingRequest`/`RoutingDecision` Pydantic models | `packages/core/src/app/llm/routing.py`, `packages/core/src/app/llm/gateway.py` (usa o engine) |
| DA-67 | Token budgeting e orçamento por tarefa: tokenizer `cl100k_base` (aproximação; fallback `len//4` para qualquer falha de carga), preços do registry, orçamento por diagnóstico em memória por `incident_id` (`DIAGNOSIS_BUDGET_USD`, reserva `LLM_BUDGET_RESERVE_RATIO`), débito do custo real, `BudgetExhaustedError` → `BUDGET_EXHAUSTED`, ledger estimado × real (migration `018_create_llm_budget_ledger.py`) | `packages/core/src/app/llm/budget.py`, `packages/core/src/app/llm/gateway.py`, `packages/core/src/app/llm/routing.py`, `packages/core/src/app/admin/repository.py`, `tests/test_budget_ledger.py`, `tests/test_tokenizer_offline.py` |
| DA-68 | Matriz de falhas e failover tipado: taxonomia fechada (`transient`, `rate_limited/quota`, `unavailable`, `timeout`, `context_limit`, `output_limit`, `budget_exhausted`, `validation_error`, `quality_failure`), mapear exceções → classe, definir retry/backoff/circuit/failover/escala por classe | `packages/core/src/app/llm/factory.py`, `packages/core/src/app/llm/gateway.py`, `tests/test_llm_gateway.py` |
| DA-69 | Checkpointing opt-in (`CHECKPOINTING_ENABLED`, default OFF): `PostgresSaver` com redação de PII no `put`/`put_writes` (`RedactingCheckpointMixin`; valores inline no jsonb incluídos), URL SQLAlchemy normalizada para libpq, `thread_id` = `incident_id` passado por nome, retomada nativa do LangGraph sem reexecutar nós concluídos; retomada lê estado redigido | `packages/core/src/app/agent/checkpointing.py`, `packages/core/src/app/agent/graph.py`, `tests/test_checkpointing.py`, `tests/test_checkpointing_postgres.py` |
| DA-70 | Métricas e FinOps: métricas Prometheus (`llm_requests_total`, `llm_tokens_total`, `llm_cost_usd_total`, `llm_budget_deviation_ratio`, `diagnosis_duration_seconds`), dashboards estendidos, validar com `scripts/validate_dashboards.py` | `packages/core/src/app/metrics.py`, `packages/core/src/app/admin/metering.py`, `deploy/grafana/dashboards/` |
| DA-71 | Resultado de busca web sanitizado (`sanitize_untrusted_input`), limitado, URL reduzida e bloco delimitado como dado não confiável antes de voltar ao LLM — tool do ReAct e `web_search_node` | `packages/core/src/app/agent/nodes.py::format_untrusted_web_hits`, `tests/test_web_search_injection.py` |
| DA-72 | Roteamento por registro de modelos: no modo gerenciado cada modelo habilitado de `llm_models` é candidato do Policy Engine; parâmetros por modelo (transporte, janela, capacidades que só restringem a origem, domínios, nível, prioridade, limite mensal bloqueante), score custo × latência com pesos em configuração, circuito por origem, failover pela lista, simulador em `/admin/models` (migration 020) | `packages/core/src/app/llm/routing.py`, `packages/core/src/app/llm/registry_routing.py`, `packages/core/src/app/llm/gateway.py`, `packages/core/src/app/admin/` (models, repository, routes, `static/models.js`), `alembic/versions/020_registry_routing.py` |
| DA-73 | UI web e Admin UI no idioma do navegador: `?lng` → cookie `iic_locale` (compartilhado) → `Accept-Language`/`navigator.languages` → `en`; catálogos pt-BR/en, `react-i18next` no React, `t()` + catálogo JSON embutido (CSP intacta) no admin, `Intl` para data/número/moeda, erros com `code` estável (`CodedHTTPException`), pseudo-locale `xx`, gate `ui_i18n` | `frontend/src/i18n/`, `packages/core/src/app/i18n/` (`__init__`, `checks`, `inventory`, `locales/`), `packages/core/src/app/api_errors.py`, `packages/core/src/app/admin/ui.py`, `packages/core/src/app/admin/templates/`, `packages/core/src/app/admin/static/`, `scripts/i18n_inventory.py` |
| DA-74 | Conteúdo do diagnóstico no idioma pedido: `IncidentRequest.locale` (`pt-BR` default · `en`; tag do navegador normalizada; outro = 422) → estado → resposta e `incidents.locale`; rule engine por `rules.<categoria>` do catálogo de conteúdo (pt-BR é a própria regra), avisos de guardrail e relatório por `content.<idioma>.json` (pt-BR byte a byte igual), prompt `en` = medido + instrução de idioma com digest próprio (gate compara o digest medido), ativação no idioma de quem cadastrou (`web_users.locale`), motivos de soberania/roteamento com código estável para as UIs; gate `content_i18n` | `packages/core/src/app/i18n/content.py`, `packages/core/src/app/i18n/locales/content.*.json`, `packages/core/src/app/agent/prompts.py` (`OUTPUT_LANGUAGE_INSTRUCTIONS`), `packages/core/src/app/agent/rules.py`, `packages/core/src/app/agent/ontology_loader.py`, `packages/core/src/app/agent/nodes.py`, `packages/core/src/app/webusers.py`, `packages/core/src/app/llm/routing.py::sovereignty_decision`, `alembic/versions/021_locale.py` |
| DA-75 | Aprovação humana no grafo: quando `escalation.should_escalate == True`, o node de diagnóstico não chama o LLM e grava `hitl_request` no estado; endpoint `/incidents/{id}/review` usa checkpoint para retomar o grafo com resposta humana (`hitl_response`); usa `compute_escalation_signal` (DA-44) e checkpointer (DA-69) | `packages/core/src/app/agent/nodes.py`, `packages/core/src/app/main.py`, `packages/core/src/app/agent/escalation.py`, `packages/core/src/app/agent/checkpointing.py`, `packages/core/src/app/models/models.py::ReviewIncidentRequest` |
| DA-76 | Aviso de IA — alerta de que o diagnóstico é produto de IA: chave `ai_warning` no catálogo de conteúdo (`pt-BR` default e `en`); campo obrigatório `ai_warning` em `DiagnosisResponse` (string vazia como default); texto do aviso embutido na template Markdown do `report.template`; UI exibe o aviso quando presente | `packages/core/src/app/i18n/locales/content.*.json`, `packages/core/src/app/models/models.py::DiagnosisResponse`, `packages/core/src/app/agent/nodes.py::report_node`, `packages/core/src/app/agent/graph.py` |
| DA-82 | Rollback de deployment — tabelas `snapshot_table`/`rollback_log` (schema apenas); endpoint removido até existir mecanismo real de rollback | `alembic/versions/aa5bc901f443_da_82_rollback_de_deployment_com_.py` |
| DA-83 | Explicabilidade XAI — campo `explanation` em `DiagnosisResponse` com texto Highlight dos chunks usados, função `_build_xai_explanation` | `packages/core/src/app/models/models.py`, `packages/core/src/app/agent/nodes.py`, `packages/core/src/app/i18n/locales/content.*.json` |
| DA-86 | UI versionamento RAG: tabela `knowledge_document_versions`, endpoints `/admin/knowledge/documents/{id}/versions`, `/rollback/{version}`, `/history/{id}` | `packages/core/src/app/admin/models.py::KnowledgeDocumentVersion`, `packages/core/src/app/admin/routes.py`, `alembic/versions/026_add_knowledge_document_versions_table.py` |
| DA-87 | Dashboard de Performance por Domínio: endpoint `/admin/metrics/domains` com janela `days` (default 30), métricas count/hit@1/latência/custo por domain (sap/saas/generic) | `packages/core/src/app/admin/metrics.py`, `packages/core/src/app/admin/routes.py`, `tests/test_domain_metrics.py` |
| DA-88 | Testes de escalonamento: script `packages/core/src/app/scripts/load_test.py` com métricas p50/p95/p99 e TPS, config `tests/load_test_config.py`, 3 testes em `tests/test_load_testing.py` | `packages/core/src/app/scripts/load_test.py`, `tests/load_test_config.py`, `tests/test_load_testing.py` |
| DA-89 | Relatórios automatizados de compliance export: endpoint `/admin/reports/compliance/export?format=pdf|xlsx`, relatório com resumo/quality/auditoria, export PDF e XLSX | `packages/core/src/app/admin/reports.py`, `tests/test_compliance_reports.py` |
| DA-90 | Documentação GRC (ISO 27001, SOC2): mapeamento, guia de auditoria, checklist | `docs/governance/GRM_MAPPING.md`, `docs/governance/GRM_AUDIT.md`, `docs/governance/GRM_CHECKLIST.md`, `tests/test_grm_documentation.py` |
| DA-91 | Testes RBAC completos para todos os endpoints | `tests/test_rbac_comprehensive.py` |
| DA-92 | Modelo canônico `qwen3.6:35b-a3b` (35B MoE, 128k ctx) desde 2026-10-13, substituindo `qwen3-coder-next:latest`; baseline histórica do promptfoo registra o Qwen; revalidação da revisão e do modelo dos manifests pendente (DA-51) | `packages/core/src/app/config.py`, `.env.example`, `docker-compose.yml`, `promptfooconfig.yaml` |
| DA-93 | Fatos × hipóteses: `DiagnosisResponse.findings`/`cause_status` montados por código (`build_findings`; LLM nunca declara fato) e `trust_level` `rule_reference` para o rule engine. As fases fiscais (contrato, XML/XSD, regras) foram movidas para o DF-e Copilot pela DA-94 | `packages/core/src/app/agent/findings.py`, `packages/core/src/app/models/models.py::Finding`, `packages/core/src/app/agent/nodes.py::_assemble_evidence`, `tests/test_da93_findings.py` |
| DA-94 | Separação de produto em monorepo: core (`packages/core/src/app/`) com protocolo `DomainPlugin` carregado por `DOMAIN_PLUGINS` (vazio = core puro, fail-closed), `IncidentRequest.domain_context` validado pelo plugin (422 `domain_context_invalid`), nó `domain_tools` antes do `retrieve`; produto DF-e Copilot (historicamente `packages/dfe/`, snapshot retirado deste checkout; canônico no repo FISC) | `packages/core/src/app/agent/domain_plugins.py`, `packages/core/src/app/agent/graph.py`, `packages/core/src/app/main.py::diagnose`, `tests/test_da94_domain_plugins.py` |
| DA-95 | Fronteiras de produto: fachada `app.sdk` (única superfície do core para produtos) + `packages/core/src/app/sdk/testing.py`; `DomainPlugin.context_schema()` obrigatório e `GET /domain-plugins`; `UI_DIST_DIR` por produto; npm workspaces com `@copilot/core-ui` (cliente, sessão, i18n `core.*`, `DiagnosisResult`, `FindingsPanel`, `SchemaForm`), shell do IIC (`frontend/`) (shell DF-e retirado deste checkout; canônico no repo FISC); gate `import_boundaries` (`architecture/boundaries.toml`) | `packages/core/src/app/sdk/`, `packages/core/src/app/agent/domain_plugins.py`, `packages/core/src/app/main.py::domain_plugins_catalog`, `packages/core/src/app/evaluation/boundaries.py`, `architecture/boundaries.toml`, `packages/core-ui/`, `frontend/`, `tests/test_da95_sdk.py`, `tests/test_da95_boundaries.py` |

**DAs candidatas (não entregues ou com implementação parcial):**
- **DA-31 — SAP AI Agent Hub registration (MCP + A2A)** · bloqueada: exige tenant Kyma.
  - **O que é.** Publicar o copiloto como agente no SAP AI Agent Hub, apontando para as
    superfícies que já existem: o servidor MCP (Streamable HTTP em `/mcp`) e a camada
    A2A (`GET /.well-known/agent-card.json` + JSON-RPC), para descoberta e orquestração
    pelo hub da SAP.
  - **Por que ainda não foi entregue.** O cadastro exige um tenant Kyma provisionado no
    SAP BTP, indisponível no ambiente atual — sem ele não há onde registrar o AgentCard
    nem o endpoint MCP.
  - **O que já existe.** As duas superfícies locais (MCP e A2A) estão prontas e pertencem
    a decisões próprias; a pendência é só a *registration* externa no hub. O número já é
    citado em `packages/core/src/app/a2a/task_manager.py` para os campos `kind`/`contextId` exigidos pelo
    spec A2A 0.3.
  - **Critério de entrada.** Tenant Kyma disponível → registrar o AgentCard e o endpoint
    MCP no hub → então esta decisão ganha seção própria em
    `docs/DECISOES_DE_ARQUITETURA.md`, linha no índice e no livro-razão, e sai desta lista.
- **DA-79, DA-84 e DA-85 — rebaixadas para candidatas em 2026-10-20.**
  - **DA-79 (multi-tenancy).** O schema (`tenant_id`, migration 022) e os filtros de
    repositório existem, mas o isolamento não é fail-closed em todos os caminhos
    (leituras diretas, exportações e credenciais). Permanece candidata até o
    isolamento ponta a ponta ser verificável. **Gap A5 (2026-11-11):** a
    propagação `IncidentRequest.tenant_id` → `CopilotState` → `build_incident_row()`
    foi corrigida e coberta por `tests/test_gap_a5_multitenancy.py`; o que falta é
    derivar o tenant da identidade (não do corpo) e filtrar verificação/exportações.
  - **DA-84 (versionamento de prompt).** Tabela, ORM e repositório existem; os
    endpoints `/admin/api/prompt/...` não foram implementados. Permanece candidata.
  - **DA-85 (A/B testing).** Tabela, ORM e repositório existem; não há endpoint de
    experimentos nem `_run_ab_test()`. Permanece candidata.
  - **Histórico.** A prosa original continua em `docs/DECISOES_DE_ARQUITETURA.md`
    §73, §75 e §76, marcada como candidata; não há force-push nem remoção de
    commits.

> A DA-32 (AMQP 1.0 via Solace Cloud) **já foi entregue** (`packages/core/src/app/events/amqp_consumer.py`,
> commit `67b78e8`). Ela ficou nesta lista até a DA-51 criar o gate
> `candidate_das_fresh`, que falha o build quando uma DA marcada como candidata
> já tem seção em `docs/ARCHITECTURE.md`.

---

> A prosa das DA-60 e DA-61 estava duplicada aqui (com a DA-61 ainda na
> versão de 11 regras). A fonte é `docs/DECISOES_DE_ARQUITETURA.md`, §51 e §52.

---

## Invariantes que NÃO devem ser alterados sem DA formal

1. `RERANKER_MODEL` → sempre `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (não o baseline ms-marco-L6)
2. `rule_engine_enabled` → `True` por default; desligar SÓ em testes que precisam forçar LLM
3. AI Gateway (`invoke_via_gateway`) é o ÚNICO ponto de entrada para o LLM no grafo — não chamar `factory.invoke_with_hybrid_fallback()` diretamente
4. `_assemble_evidence()` NUNCA usa autoavaliação do LLM — só fontes observáveis deterministicamente
5. Capability Registry (`mcp/policy.py`) é FAIL-CLOSED — tool sem entrada no registry é negada
6. `classify_domain()` em `supervisor.py` é 100% determinístico (sem LLM)
7. `generic_diagnosis_node` existe para `agent_domain="generic"` — não reutilizar `saas_diagnosis_node`
8. **Modelo NUNCA entra na tabela de rotas** — `llm_model` é texto livre; `llm/routes.py` declara só ONDE o dado sai e O QUE o destino aceita (DA-45). Há teste que falha se um nome de modelo entrar como chave de rota
9. **Capacidade é por ORIGIN, não por rótulo** — `openai` apontando para Gemini e para api.openai.com não são o mesmo destino. Mesma razão de DA-43 (DA-45). **Emenda DA-72:** a origem é o teto; um modelo do registro pode só **restringir** (`supports_tools=false` etc.), nunca ampliar
10. `llm_send_seed=None` (default) = DA-2 ativa (seed=42). `None` NÃO pode ser lido como "não enviar" — destino desconhecido recebe seed; só origens registradas como incompatíveis não recebem
11. Rota `require_loopback` e `require_loopback=False` são mutuamente exclusivos — `local_lab` apontando para a internet, e `enterprise_azure` apontando para loopback, falham no boot
12. **Correlação incidente↔sistema é fail-closed** — `packages/core/src/app/admin/correlation.py` só resolve por `connector_type` quando há UM único candidato; com 2+ devolve `ambiguous` com a lista. Nenhuma superfície (UI, API, dashboard) escolhe um sistema por conta própria (DA-50)
13. `verified` ≠ `verified_at` — `POST /incidents/{id}/verify` grava `verified_at` sempre, mas `diagnosis_correct=None` fica NULL. Coagir para `True` infla a acurácia nos dashboards (DA-50)
14. **Gate de qualidade roda junto com a suite** — `uv run python scripts/quality_gate.py` (DA-51) valida dataset de avaliação, corpus, invariante do reranker, configs do promptfoo, a lista de DAs candidatas **e o livro-razão das DAs em três direções**: `implemented_das_documented` (prosa ↔ registro), `das_index_current` (índice de `docs/DECISOES_DE_ARQUITETURA.md`, incluindo unicidade de seção) e `da_registered` (DA citada em `packages/core/src/app/`, `scripts/`, `alembic/` tem linha na tabela). `da_table_unique` impede linhas duplicadas no registro. Prosa de decisão mora em `docs/DECISOES_DE_ARQUITETURA.md` (`### N. Título (DA-N)`); `docs/ARCHITECTURE.md` é local alternativo declarado para DA-32/33/34/35. DAs entregues juntas compartilham uma seção (`(DA-46/47/48)`). `docs/QUALITY_GATES.md` documenta o que eles NÃO cobrem
15. **Ausência de evidência nunca é "sem drift"** — a DA-52 tem **quatro** estados (`clean`, `drift`, `first_observation`, `unverified`) e `unverified` é um deles. `first_observation` (sem baseline) e `unverified` (sem leitura) são distintos de `clean`, e `unverified` nunca abre incidente nem grava/apaga baseline
16. **`system_contracts` é append-only e sem FK** para `integration_systems` — histórico de observação, não cadastro. Migration 005; desde a 011 um trigger nega UPDATE/DELETE (TRUNCATE segue permitido)
17. **Só `breaking` abre incidente** de drift; additive não. Rename provável é **breaking com `hint`** (`packages/core/src/app/contracts/diff.py::_pair_renames`): para o consumidor o efeito é o mesmo de remover o campo, e o hint evita dois alarmes. `cosmetic` não é emitido hoje (a normalização descarta anotação/versão/namespace, invariante 18). Breaking cuja entrega falha **não grava baseline**: a próxima observação re-detecta e reemite (validação 2026-10-07)
18. **Fingerprint nunca é do XML bruto** — Properties/Entities/Annotations são `tuple` ordenadas e namespace/versão volátil ficam de fora. Sem isso o SAP republicando o serviço gera drift todo dia
19. `get_sync_session_factory()` é cacheado **chaveado pela URL** e nunca cacheia `None` — `lru_cache` de zero args sobre `settings` mutável travava `None` em cache sem erro (achado pelo e2e da DA-52)
20. **Texto de prompt só muda com o promptfoo junto** — o gate `prompt_digest_measured` (DA-53) reprova se o digest de `packages/core/src/app/agent/prompts.py` divergir de `data/eval/prompt_baseline.json`. Isso inclui editar um `Field(description=)` do `DiagnosisModel`, que o LangChain injeta no schema de tool-calling. Depois de mudar de propósito: rode o promptfoo e regrave com `--write-prompt-baseline`
21. **`prompt_digest`/`prompt_version` são NULL quando o rule engine encerra** (DA-53) — um diagnóstico sem LLM não foi produzido por prompt nenhum. Default `"desconhecido"` fabricaria procedência, o mesmo erro da invariante 13
22. `evidence_strength` é FLOAT (migration 002) — nunca usar predicado textual (`IN ('high','critical')`) em query de dashboard/relatório. `scripts/validate_dashboards.py` roda as 45 queries contra o Postgres real antes de dar o dashboard como bom
23. **Nenhum conector novo entra só no registro** — `po` (DA-56) precisou de 7 edições em 6 arquivos: registro (`_REGISTRY` + `_REAL_MODE_SETTING`), os **dois** Literals de `interface_type` em `packages/core/src/app/models/models.py` (request e envelope), supervisor, choices do CLI, dropdown da UI e `CONNECTOR_TYPES` do catálogo admin. O gate `connector_reachable` cobre as seis superfícies, e cada Literal é conferido por separado — a união dos dois mascararia a queda de um deles. Sem a 6ª superfície (`CONNECTOR_TYPES`), o conector aceito em todo o produto fica invisível na tela que responde "qual sistema é", que é onde a correlação DA-50 acontece. A DA-57 adicionou a **7ª superfície** (seed de `web_search_sources` na migration 008) e a **8ª** (`<select name="connector_type">` de `packages/core/src/app/admin/templates/systems.html`). As duas ausências são de tipos diferentes e por isso as duas são verificadas: sem linha no seed o conector fica **sem busca web, sem erro nenhum**; sem linha no formulário ele **não tem como ter `integration_system`**, e a correlação DA-50 cai no fallback por `connector_type`, que é fail-closed com ambiguidade. A segunda não é morte do conector, é falha silenciosa de correlação — e por isso ela não pode ser inferida de `CONNECTOR_TYPES`, que é a-tupla do catálogo, não o formulário. Desde a DA-63, a superfície do supervisor é `domains` em `packages/core/data/skills/diagnose_incident.yaml` (o supervisor deriva `_DOMAIN_INDEX` dali e falha no import se o índice vier vazio). A DA-58 adicionou a **9ª superfície** (`data/connector_coverage.yaml`), verificada por um gate **próprio** (`connector_coverage`) e não dentro de `connector_reachable`: conector registrado sem linha de cobertura funciona perfeitamente e simplesmente **não aparece no mapa**, o que subestima o alcance do repo sem erro nenhum. Ficou em gate separado porque a falha ali tem nome e mensagem próprios, e a resposta genérica de `connector_reachable` ("não aparece nessa superfície") esconderia qual dos dois eixos quebrou
24. **`web_search_sources` é fail-closed e não tem fallback em código** (DA-57) — `resolve_approved_source()` devolve `None` (⇒ sem busca web) sem `DATABASE_URL`, sem tabela, sem linha, com linha desabilitada ou sem `site_filter`/`tech_term`; **falha de banco também é `None`, não exceção**, porque é um fallback opcional do RAG. Nunca reintroduzir um dict de emergência: ele traria de volta o `approved` que era no-op, e o efeito seria invisível. `interface_type` é imutável no PATCH (trocá-lo deixaria a linha servindo o conector errado)
25. **Cobertura não é booleano e `unknown` não é `none`** (DA-58) — o mapa tem 3 níveis: `dedicated` (conector feito para o produto), `generic` (cliente de **mecanismo** alcançaria se a URL apontasse, **nunca validado** contra ele) e `absent`. Colapsar em booleano faria "cliente OData alcançaria" virar "temos conector de S/4HANA", que é a mentira que a matriz de `docs/ARCHITECTURE.md` já proíbe com outro vocabulário. Mecanismo `unknown` **não** vira lacuna: a lacuna vira trabalho de código, e a ausência de dado é trabalho de fonte. `MDI` é nome de mecanismo (`{level, note}`), nunca nível. E a **armadilha registrada**: o docstring de `apimanagement_connector.py` diz "API Management / Integration Suite", mas o código lê eventos de *analytics* — é observabilidade, não orquestração, então **não** fecha a coluna `integration_suite` (22 lacunas). Como as 76 lacunas são o relatório e não um defeito, o gate `connector_coverage` reprova só por **incoerência** (conector sem linha, produto fantasma, doc desatualizado)

---

## Trust levels da Evidence Layer

| trust_level | Quando |
|---|---|
| `system_observed` | Conector real (não mock) OU ferramenta determinística sobre dado do incidente (DA-93) |
| `rule_reference` | Regra curada do rule engine (DA-33) — referência, não observação do incidente (DA-93) |
| `simulated` | Conector mock ou fallback |
| `retrieved_document` | Chunk RAG (Qdrant) ou histórico GraphRAG |
| `web_untrusted` | Resultado de busca web (DuckDuckGo) |
| `user_reported` | Descrição textual do incidente (mais fraco) |

---

## Limitações conhecidas (aceitas, não regredir)

- Testes de integração (`-m integration`) requerem Qdrant/Ollama locais; são pulados automaticamente sem eles
- `StreamableHTTPSessionManager.run()` — só pode ser chamado UMA vez por processo
- GraphRAG (Neo4j) é opt-in; desligado por default — não ativar em testes unitários
- Backend `device_bash` cloud não alcança `localhost` da máquina do usuário — usar Claude Code CLI local para testes de integração reais
- `starlette.Mount()` não propaga lifespan ASGI para sub-apps
- **Matriz de validação dos conectores é uma afirmação por conector** — RFC, ServiceNow, Salesforce e CAP foram validados contra instância real; **OData, Workday, Ariba, SuccessFactors e PO/PI não** (PO/PI por causa de API não pública); APIManagement tem schema **especulativo**, nem formato confirmado. `docs/ARCHITECTURE.md` é a fonte, e o gate `connector_validation_matrix` exige que ela cubra todo conector registrado — mas o gate atesta que a afirmação *existe*, não que seja verdadeira. Nunca apresentar "tem conector" como "foi validado"

---

## Como registrar uma nova DA

1. Implementar e validar com testes
2. Adicionar entrada na tabela de DAs acima neste `CLAUDE.md`
3. Adicionar seção `### N. Título (DA-N)` em `docs/DECISOES_DE_ARQUITETURA.md` com problema/solução/limitações
   — o `(DA-N)` é obrigatório: sem ele a prosa existe mas é invisível para qualquer
   busca por número, que foi exatamente o que aconteceu com 15 seções. DAs entregues
   na mesma mudança podem compartilhar a seção (`(DA-46/47/48)`). Se a DA criou
   tabela/esquema, cite as migrations no arquivo `NOME_*.py` exato (ex.:
   `005_create_system_contracts.py`), não só o número — número isolado quebra a
   referência quando o arquivo se renomeia; o CI roda `alembic upgrade head` +
   `alembic check` contra Postgres real no job `migrations_and_dashboards`.
4. Acrescentar a linha `| DA-N | ... |` na tabela acima e a entrada no **índice** de `docs/DECISOES_DE_ARQUITETURA.md`
   (seção `## Índice`). Os dois gates reprovam o build se algum dos dois faltar
5. Commitar com prefixo `feat(DA-N):` no commit message

## Documentação bilíngue

PT em `docs/` é a fonte; EN em `docs/en/` acompanha; alterações entram primeiro no PT; cabeçalho de cada arquivo EN registra o commit-fonte.

---

## Debug rápido no VS Code

`.vscode/launch.json` tem 14 configurações prontas:
- **Debug: graph.py (caso IDoc travado)** — exercita RFC + regra 51
- **Debug: FastAPI (uvicorn)** — servidor com breakpoints
- **Debug: pytest (tudo)** / **(só unitários, rápido)**
- **Debug: graph.py (texto livre)** — prompt interativo

Ver também: docs/learning/TUTORIAL_ARQUITETURA_DEBUG.md (tutorial local, fora do versionamento).

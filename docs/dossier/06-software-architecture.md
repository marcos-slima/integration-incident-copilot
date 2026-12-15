# 06 — Software Architecture

> **Review note.** The file counts in the historical R5 baseline are observations for that revision. The current split is described in [repository ownership](../REPOSITORY_OWNERSHIP.md).

This chapter combines the component view (spec §9) and the source-code view (spec §10). Its main question is *why the code is shaped this way*.

## 6.1 Repository layout

| Path | Role | Why it exists as a separate unit |
|---|---|---|
| `iic_copilot/` | IIC product entry point through `app.sdk` | Explicit consumer contract |
| `packages/core/src/app/` | Shared runtime compatibility snapshot | Pipeline and infrastructure internals |
| `packages/core-ui/` | Shared UI compatibility snapshot | Session, client contract and neutral components |
| `alembic/versions/` | 29 schema migrations (001–028 + DA-82) | Schema changes reviewed and replayable; append-only triggers live here (migration 011) |
| `data/sample_docs/` | 15 curated incident playbooks | The curated tier of RAG, versioned with the code |
| `packages/core/data/skills/*.yaml` | Declarative capabilities (`diagnose_incident`, `list_connectors`) | Single source of truth for the domain router and the capability registry (DA-63) |
| `data/eval/` | RAG evaluation set (110 items), prompt baseline, promptfoo and reranker results | Evaluation is data under version control, not a one-off notebook |
| `packages/core/src/app/ontology/error_codes.ttl` | SKOS error taxonomy | Knowledge expressed as data, with a hardcoded fallback |
| `frontend/` | React 19 + TypeScript 6 + Vite 8 + react-i18next SPA | Built in a separate Docker stage, served by FastAPI as static files |
| `deploy/kyma/`, `deploy/local/` | Kubernetes bundle and k3d overlay | One bundle, validated on generic K8s |
| `deploy/grafana/` | COI/IOC, SOC, iPaaS and Systems dashboards | Versioned operational views |
| `scripts/` | Quality gate, ingestion wrapper, diagram generator, benchmarks, contract drift check, k3d validation | Repeatable engineering operations |
| `tests/` | 129 test files (1,943 tests at R5) | Behaviour and documentation guarded together |
| `promptfooconfig*.yaml` | LLM evaluation suites | Model choice is evidence-based (DA-4/8/92) |
| `CLAUDE.md`, `AGENTS.md` | DA index, invariants, playbook for AI coding agents | The project is built with AI agents; the invariants keep them from breaking decisions |

## 6.2 Package structure of `packages/core/src/app/`

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    L1["<b>Interface</b><br/>main.py · events/ · a2a/<br/>mcp/ · admin/<br/>auth · auth_guard · rate_limit"]
    L2["<b>Application</b><br/>agent/ — graph · nodes · supervisor<br/>rules · escalation · prompts · state<br/>queue.py · services/"]
    L3["<b>Domain services</b><br/>rag/ · ontology/ · contracts/<br/>llm/ · validation/ · redaction.py"]
    L4["<b>Infrastructure adapters</b><br/>connectors/ · circuit_breaker.py<br/>db.py · metrics.py · config.py"]
    L1 --> L2 --> L3 --> L4
    L1 -.-> L4
    classDef e fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef o fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef k fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef a fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef i fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef opt fill:#fffbe6,stroke:#c9a92b,color:#1a1a1a,stroke-dasharray: 4 3
    class L1 e
    class L2 o
    class L3 k
    class L4 i
```

The adapters construct an `IncidentRequest` for the same pipeline. REST synchronous returns `DiagnosisResponse`; MCP returns a tool result; A2A exposes a task; asynchronous REST and webhook return an acceptance response before the job completes.

[Product import boundaries](../../architecture/boundaries.toml) are enforced by the `import_boundaries` gate (DA-95). Internal layers of the shared core follow conventions and retain incremental type checking.

## 6.3 Component catalogue

| Component | Responsibility | Interfaces (in → out) | Key dependencies | Patterns | Errors / degradation | Security | Observability | Scaling |
|---|---|---|---|---|---|---|---|---|
| **API edge** `packages/core/src/app/main.py` | HTTP surface, auth deps, rate limits, readiness, SPA hosting, MCP mount | HTTP → `run_diagnosis`, queue, verify/review | FastAPI, slowapi | Dependency injection (`Depends`), facade | Coded errors via `packages/core/src/app/api_errors.py` (DA-73); 503 + `Retry-After` on capacity; global handler returns only an `error_id` on unexpected failure | 4 keys + session; CSP for admin | `/health`, `/ready`, `/metrics` | Stateless; HPA |
| **Orchestrator** `packages/core/src/app/agent/graph.py` | Build/compile graph once, admission control, timeout watchdog, response assembly, escalation, persistence | `IncidentRequest` → `DiagnosisResponse` | LangGraph, ThreadPoolExecutor | State machine, singleton (lazy compiled graph), bulkhead (semaphore 4) | Timeout → error; the watchdog does not cancel the worker thread (known limit) | — | Langfuse `trace_id` captured into the response | Per-process bulkhead |
| **Supervisor** `packages/core/src/app/agent/supervisor.py` | Domain = sap/saas/generic | state → `agent_domain` | Skill registry | Lookup table from YAML | Unmapped type → text heuristic → SAP or generic | — | span | O(1) |
| **Connector layer** `packages/core/src/app/connectors/` | Read facts from 10 systems | `fetch(identifier)` → `ConnectorResult` | httpx, pyrfc (optional) | Abstract base + registry, strategy, circuit breaker, token cache | **Never raises**: `status="error"`, `is_fallback=True` | Identifier charset validation; credentials from settings/registry | `record_response_outcome` | Shared Redis circuit |
| **Retriever** `packages/core/src/app/rag/retriever.py` | Hybrid dense+BM25 (RRF), rerank, calibrated admission, reference fallback | query → hits | qdrant-client, fastembed, sentence-transformers | Pipeline, lazy model singletons | Qdrant down → `[]` (DA-65) | Chunks sanitised before the prompt | rerank raw + calibrated scores kept | CPU-bound reranker in each pod |
| **Rule engine** `packages/core/src/app/agent/rules.py` | Match known errors with bounded regex and negation | text → `ErrorRule` or none | rdflib (taxonomy) | Specification, data-driven rules with fallback | Taxonomy load failure → hardcoded rules | — | `matched_source=rule_engine:<name>` | O(rules) |
| **Diagnosis node** `packages/core/src/app/agent/nodes.py::_run_diagnosis_agent` | Rules → escalation pre-check → HITL or ReAct LLM → guardrails | state → `diagnosis` | LangGraph `create_react_agent` | Chain of responsibility, template (shared across 3 personas) | Structured output fails → retry without schema → regex JSON → `_fallback_diagnosis` | Untrusted input sanitised + redacted | Prompt version/digest; debug print | LLM-bound |
| **Guardrails & evidence** `packages/core/src/app/agent/nodes.py` | Cap confidence, check the cited source, build evidence and XAI | diagnosis → bounded diagnosis | — | Pure functions | — | No LLM self-assessment (invariant 4) | Evidence list in response | Pure CPU |
| **Escalation** `packages/core/src/app/agent/escalation.py` | Deterministic `should_escalate` with reason codes | state → `EscalationDecision` | — | Immutable value object, ordered rules | — | No PII in log fields | `as_log_fields()` | Pure CPU |
| **AI Gateway** `packages/core/src/app/llm/gateway.py` + `packages/core/src/app/llm/routing.py` | Sensitivity, eligibility, scoring, budget, failover, metering | prompt builder → LLM response + `GatewaySelection` | LangChain chat models | Facade, policy engine (eligibility → scoring), context variable for the last selection | `PolicyViolationError`; typed failure classes (DA-68) | Fail-closed sovereignty by origin | Routing decision auditable; latency, tokens, cost metrics | Shared circuit breaker |
| **LLM factory** `packages/core/src/app/llm/factory.py` | Build a provider client from settings or registry | provider name → `BaseChatModel` | langchain-ollama/openai | Factory, hybrid fallback | Fallback only on transport failure | Credentials decrypted at use | — | — |
| **Persistence** `packages/core/src/app/services/` | Record incidents, repositories for prompts, A/B tests, web sources | response → row | SQLAlchemy async/sync, Alembic | Repository, best-effort write | DB failure never fails the diagnosis | Redacted description, Fernet `evidence_json` | — | Postgres |
| **Admin** `packages/core/src/app/admin/` | Registry, credentials, systems, users, usage, knowledge versions, reports | `/admin/api/*`, Jinja2 shell | SQLAlchemy, cryptography | Repository, thin controllers | Fail-closed registry when enabled | `ADMIN_API_KEY`, CSP `script-src 'self'` | Usage metering | — |
| **Events** `packages/core/src/app/events/` | CloudEvents webhook, AMQP 1.0 consumer, idempotency | envelope → job/diagnosis | qpid-proton, RQ, Redis | Idempotent consumer, competing consumers, async wrapper over a blocking reactor | Invalid → 422 / AMQP REJECTED; processing error → MODIFIED (redelivery) until `AMQP_MAX_REDELIVERIES`, then REJECTED → broker DMQ; RQ retry 3× + FailedJobRegistry | Dedicated key | Logs CloudEvents metadata only | Workers scale independently |
| **A2A** `packages/core/src/app/a2a/` | JSON-RPC `message/send`, `tasks/get`, agent card | JSON-RPC → task | Redis task store | Adapter, store with Redis or in-memory | −32601 unknown method | Dedicated key | — | Redis task store across pods |
| **MCP** `packages/core/src/app/mcp/` | Tools `diagnose_incident`, `list_connectors`; policy | MCP Streamable HTTP | `mcp` SDK v2 | Capability registry, fail-closed `enforce()` | Unregistered tool → `PolicyDeniedError` | Scopes / risk per tool | — | Stateless |
| **Contracts** `packages/core/src/app/contracts/` | OData `$metadata` drift | connector → baseline/diff/incident | defusedxml | Canonical hashing, append-only baseline | `unverified` never opens an incident | Safe XML parsing (B314) | — | Batch / scheduled |
| **Ontology** `packages/core/src/app/ontology/`, `app/agent/ontology_*.py` | SKOS taxonomy, Neo4j load, ontology-aware retrieval | TTL → rules / graph | rdflib, neo4j | Data-driven taxonomy | ⚠️ Defects when enabled (R5) | — | — | — |

## 6.4 Design patterns in use

| Pattern | Where | Why it was chosen |
|---|---|---|
| **State machine** (LangGraph `StateGraph`) | `packages/core/src/app/agent/graph.py::build_graph` | Explicit, testable, generated-diagram control flow; checkpointable for HITL |
| **Registry + Strategy** | `packages/core/src/app/connectors/__init__.py::get_connector`, `packages/core/src/app/mcp/skill_registry.py` | Add vendors and capabilities without editing the core |
| **Chain of responsibility** | Specialist node: rule → escalation → LLM → guardrails | Cheapest and most reliable answer first |
| **Facade** | `packages/core/src/app/llm/gateway.py::invoke_via_gateway` | One choke point for policy, budget, metering, failover |
| **Policy engine (eligibility → scoring)** | `packages/core/src/app/llm/routing.py::evaluate_routing` | Hard constraints (sovereignty, capability, circuit) can never be outweighed by preferences (cost, latency) |
| **Circuit breaker** | `packages/core/src/app/circuit_breaker.py` (Redis-backed, in-memory fallback) | Stop hammering failing providers and connectors; shared across replicas (DA-41) |
| **Bulkhead** | `_graph_invoke_semaphore` + `_graph_invoke_pool` | Bound the concurrent LLM-heavy work per process |
| **Idempotent consumer** | `packages/core/src/app/events/idempotency.py` | At-least-once delivery from brokers and webhooks |
| **Repository** | `packages/core/src/app/services/incident_repository.py`, `packages/core/src/app/admin/repository.py` | Persistence isolated from the pipeline; the DB is optional |
| **Immutable value objects** | `EscalationDecision`, `ConnectorResult`, `RoutingDecision` | Decisions cannot be mutated after they are made; safe to log and audit |
| **Null object / graceful fallback** | In-memory task store, in-memory circuit, rules fallback, `[]` retrieval | "Clone and run" and fail-soft availability |
| **Decorator** | `observe_span` | Tracing without polluting node logic |
| **Versioned artifact** | `packages/core/src/app/agent/prompts.py::PromptSpec` (version + digest) | Prompt changes are detectable and attributable (DA-53) |

## 6.5 Principles: how SOLID and clean architecture apply, pragmatically

| Principle | Applied | Where it is bent, and why |
|---|---|---|
| **Single responsibility** | Connectors, gateway, retriever, escalation, recorder are cohesive | `packages/core/src/app/agent/nodes.py` (1,615 lines) gathers node functions, guardrails, evidence and web search. Accepted to keep the pipeline readable in one place; a candidate for splitting (`guardrails.py`, `evidence.py`, `web_search.py`) |
| **Open/closed** | New connector or skill = new class or YAML plus registry entry; the 9-surface gate enforces completeness | — |
| **Liskov** | Every connector honours `fetch() → ConnectorResult` and never raises | — |
| **Interface segregation** | Contract probing is a separate method (`fetch_contract`) used only by OData (DA-52) | — |
| **Dependency inversion** | Nodes depend on `BaseChatModel`, `SAPConnector`, embedding interface | Settings are a global singleton (`packages/core/src/app/config.py::settings`) rather than injected. Simpler for a monolith; tests override it via fixtures (`tests/conftest.py`) |
| **Separation of concerns** | Channels ↔ pipeline ↔ AI control ↔ persistence | — |
| **Configuration management** | `pydantic-settings`, `.env`, runtime overrides from DB (`llm_runtime_config`), Kyma ConfigMap/Secret; env vars cited in docs are gate-checked (`docs_env_vars`) | — |

## 6.6 Error-handling model

| Error class | Handling | Example |
|---|---|---|
| Invalid input | 422 with the field pointer, never echoing the value | CloudEvents without `specversion` |
| Authentication | 401; brute-force counters; session revocation | `packages/core/src/app/auth_guard.py::register_failure` |
| Capacity | 503 + `Retry-After` | Semaphore exhausted |
| Infrastructure unavailable | Degrade the feature, continue the request | Qdrant down, Neo4j down (`(DriverError, TransientError)` only, DA-21) |
| LLM transport failure | Circuit + backoff + next eligible provider | DA-20/68 |
| LLM application failure | Propagate, never masked by fallback | Malformed JSON; invalid prompt |
| Policy violation | Explicit `PolicyViolationError`, never a silent cloud fallback | Confidential data with only cloud configured |
| Unexpected exception | Client receives `error_id` only; stack trace in logs | Global exception handler in `packages/core/src/app/main.py` |
| Persistence failure | Logged; the diagnosis is still returned | `record_incident` best-effort |

## 6.7 Why the code is structured this way

1. **The AI is the least trusted component**, so it is boxed: one node type, one gateway, guardrails afterwards, evidence assembled by code.
2. **Optional infrastructure is a product requirement** (teams without BTP, demos, CI without GPUs), so every adapter has a degraded mode and imports lazily.
3. **The project is co-developed with AI coding agents.** Invariants in `CLAUDE.md`, quality gates and generated diagrams are machine-checkable guardrails that stop a coding agent from silently reverting a decision. One concrete reason: an AI-generated A2A implementation once overwrote work from a parallel session, which made "verify the repository state before generating code" a standing rule.
4. **Every change of meaning gets a DA**, and the gate `da_registered` fails if code references a DA that is not indexed.

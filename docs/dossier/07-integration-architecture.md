# 07 — Integration Architecture

IIC is an integration product in two senses: it **is integrated** (channels in) and it **integrates** (facts and models out). Both directions follow the same rule: *one canonical contract inside, adapters at the edge*.

## 7.1 Inbound interfaces

| Surface | Endpoint / transport | Style | Contract | Auth | Rate limit | Evidence |
|---|---|---|---|---|---|---|
| REST sync | `POST /diagnose` | Synchronous request/response | `IncidentRequest` → `DiagnosisResponse` | Session cookie or `X-API-Key` | 10/min | ✅ `packages/core/src/app/main.py` |
| REST async | `POST /diagnose/async`, `GET /diagnose/async/{job_id}` | Asynchronous with polling | Same + `job_id` | Same | 10/min | ✅ `packages/core/src/app/queue.py::enqueue_diagnosis` |
| Event webhook | `POST /events/incident` | Asynchronous, 202 Accepted | **Strict CloudEvents 1.0**, `type=com.sap.integration.incident.detected.v1` | `X-Event-Mesh-Api-Key` | 10/min | ✅ `packages/core/src/app/models/models.py::IncidentEventEnvelope` |
| Event broker | AMQP 1.0 broker queue; confirm the configured SAP messaging offering in the target tenant | Asynchronous consumer, manual credit flow (initial `amqp_prefetch`, then 1 per settled message) | Same envelope | Broker credentials, TLS | Broker flow control | ✅ `packages/core/src/app/events/amqp_consumer.py::AmqpConsumerTask` |
| A2A | `POST /a2a` (JSON-RPC 2.0: `message/send`, `tasks/get`), `GET /.well-known/agent-card.json` | Sync or non-blocking task | A2A 0.3 task model | Dedicated A2A key | Explicit limit, same as `/diagnose` | ✅ `packages/core/src/app/a2a/server.py` |
| MCP | `/mcp/` (Streamable HTTP) — tools `diagnose_incident`, `list_connectors` | Tool call | MCP tool schema | API key + capability policy | — | ✅ `packages/core/src/app/mcp/server.py` |
| Human loop | `POST /incidents/{id}/review`, `POST /incidents/{id}/verify` | Synchronous | `ReviewIncidentRequest`, `VerifyIncidentRequest` | Session or API key | 10/min | ✅ `packages/core/src/app/main.py` |
| Admin | `/admin/api/*` | REST CRUD | Pydantic models in `packages/core/src/app/admin/routes.py` | `ADMIN_API_KEY` | — | ✅ |
| Policy | `GET /llm/policy` | Read-only | Effective sovereignty/routing policy | Session or API key | — | ✅ `packages/core/src/app/llm/gateway.py::describe_effective_policy` |

**Why five channels and one pipeline.** Integration incidents are raised by people (UI), by systems (ITSM, monitors, brokers) and, more and more, by other agents (Joule-class, ITSM copilots). Each channel is a thin adapter that produces an `IncidentRequest` and calls `run_diagnosis`. That gives one behaviour, one test surface and one evidence model, whatever the entry point.

## 7.2 Outbound interfaces

| Target | Protocol | Purpose | Auth | Timeout | Resilience |
|---|---|---|---|---|---|
| SAP CPI / Integration Suite | OData v2 over HTTPS | Message processing facts | OAuth2 client credentials | 10 s | Circuit per system, token cache |
| SAP ECC / S/4HANA | RFC (pyrfc + NW RFC SDK 7.50) | IDoc / system facts | User/password | `rfc_timeout_seconds=20` | Only communication failures count for the circuit |
| SAP PO/PI | REST facade (Message Monitor) | Message status | Basic or OAuth2 (via APIM) | per connector | Same |
| SAP CAP on BTP | OData v4 | App-level errors | XSUAA OAuth2 | per connector | Same |
| SAP SuccessFactors EC | OData v2 `PerPerson('<id>')` | Employee/replication facts | OAuth2 | per connector | Same |
| SAP API Management | Analytics events API | Throttling / auth failures | OAuth2 | per connector | Same — ⚠️ schema not validated against a tenant |
| SAP Ariba, Workday, Salesforce, ServiceNow | REST / SOQL / Table API | Vendor-side facts and ITSM tickets | OAuth2 / Basic | per connector | Same |
| LLM providers | HTTPS (Ollama, OpenAI, Azure OpenAI) | Inference | Fernet-stored keys | `llm_request_timeout_seconds=90` | Circuit (3 failures / 30 s), typed failover |
| Qdrant | HTTP/gRPC | Retrieval | Optional key | client default | Degrade to `[]` |
| Neo4j | Bolt | Graph history | User/password | driver default | Skip on `(DriverError, TransientError)` |
| DuckDuckGo | HTTPS | Web search tool (opt-in) | — | — | Fail-closed policy; results sanitised |
| SMTP (Mailpit / Resend) | SMTP / API | User activation e-mails | Provider key | — | — |

## 7.3 Integration patterns and how each is implemented

| Pattern | Implementation | Evidence |
|---|---|---|
| **Canonical data model** | `IncidentRequest` / `DiagnosisResponse` / `Evidence` shared by every channel | ✅ `packages/core/src/app/models/models.py` |
| **Adapter per system** | `SAPConnector` subclasses; one setting per connector switches real vs demo | ✅ `packages/core/src/app/connectors/__init__.py` (`_REAL_MODE_SETTING`) |
| **Synchronous vs asynchronous** | UI, MCP and A2A blocking are sync (human or agent waiting); events and the async API are queued, to decouple acceptance from execution; the webhook and async submission still have rate limits | ✅ DA-23 limitation (1) resolved by RQ (`packages/core/src/app/queue.py`) |
| **Queue-based load levelling** | RQ on Redis; workers scale separately from the API | ✅ `deploy/kyma/worker.yaml` |
| **Retry with backoff** | RQ `Retry(max=3, interval=[10, 60, 300])` for events; gateway backoff for LLM transport failures; AMQP redelivery up to `amqp_max_redeliveries=3` | ✅ `packages/core/src/app/queue.py::enqueue_incident_event`, `packages/core/src/app/llm/failures.py` |
| **Dead letter** | RQ `FailedJobRegistry`; AMQP REJECTED after max redeliveries → broker DMQ | ✅ `packages/core/src/app/events/amqp_consumer.py`; ⚠️ DMQ depends on broker queue config |
| **Idempotent receiver** | Key = `(source, id)`; Redis claim with a processing lease → completed/released; RQ `job_id` as a second level; in-memory fallback | ✅ `packages/core/src/app/events/idempotency.py::is_duplicate`, `packages/core/src/app/events/idempotency.py::mark_completed` |
| **Circuit breaker** | Per connector (5 failures / 30 s) and per LLM provider (3 / 30 s). Only availability failures (5xx, 429, network) count; 401/403 never open it | ✅ `packages/core/src/app/circuit_breaker.py`, `packages/core/src/app/connectors/base.py::circuit_breaker_guard` |
| **Timeouts** | Connector HTTP timeouts, RFC 20 s, LLM 90 s, graph 180 s watchdog, readiness probe timeout | ✅ `packages/core/src/app/config.py` |
| **Bulkhead / admission control** | 4 concurrent graph invocations per process; excess → 503 + `Retry-After` | ✅ `packages/core/src/app/agent/graph.py` |
| **Correlation** | `incident_id` generated per run; exposed in eligible response modes and recorded in SQL when persistence succeeds; Langfuse `trace_id` in the response and DB; CloudEvents `id`/`source` as event key; A2A `contextId` = task id | ✅ `packages/core/src/app/agent/graph.py::run_diagnosis`, `packages/core/src/app/a2a/task_manager.py` |
| **Distributed tracing** | Langfuse spans per node (`observe_span`), masked with `redact_pii_deep` | ✅; ⚠️ no W3C `traceparent` propagation to/from callers |
| **Contract monitoring** | OData `$metadata` normalisation + canonical hash + breaking/additive diff | ✅ `packages/core/src/app/contracts/`; DA-52 |
| **Error normalisation** | Connectors never raise: `ConnectorResult(status="error", is_fallback=True)` | ✅ `packages/core/src/app/connectors/base.py::token_error_result` |

### Event-driven flow (webhook and AMQP)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","actorBkg":"#dce9f7","actorBorder":"#3d6a99","noteBkgColor":"#fff5e6","noteBorderColor":"#c98a2b","fontSize":"12px"}}}%%
sequenceDiagram
    autonumber
    participant SRC as Monitor / Event Mesh
    participant API as /events/incident
    participant IDM as idempotency (Redis)
    participant Q as RQ queue
    participant W as worker
    participant P as run_diagnosis
    SRC->>API: CloudEvent (source, id, data)
    API->>API: strict envelope validation (422 on error)
    API->>IDM: claim (source,id) with lease
    alt duplicate
        IDM-->>API: seen
        API-->>SRC: 202 (no new job)
    else new
        API->>Q: enqueue (job_id, Retry 3×)
        API-->>SRC: 202 + job_id
        Q->>W: job
        W->>P: IncidentRequest
        alt success
            W->>IDM: mark_completed
        else failure
            W->>IDM: release (retry can reprocess)
        end
    end
```

Without `REDIS_URL` (development), the webhook runs the diagnosis in FastAPI `BackgroundTasks`. That path is **not durable**, and the code documents it.

## 7.4 Positioning against the SAP integration and AI portfolio

| SAP component | Relationship today | Status | Evidence |
|---|---|---|---|
| **SAP BTP, Kyma runtime** | Target runtime: Deployment, HPA, APIRule, ConfigMap/Secret, worker | Bundle validated on k3d; ⚠️ not applied to Kyma | `deploy/kyma/`, `docs/EVIDENCIA_K3D_2026-10-18.md` |
| **SAP Integration Suite – Cloud Integration** | Source of facts (OData connector) and of incidents (event type defined for CPI monitors) | Demo mode; ⚠️ not validated against a tenant | `packages/core/src/app/connectors/odata_connector.py` |
| **SAP Event Mesh / Advanced Event Mesh** | Event channel: CloudEvents over AMQP 1.0 (switched from AMQP 0.9.1, which these brokers do not support) | Unit-tested; ⚠️ real broker untested | DA-32/40 |
| **SAP API Management** | Source of throttling/auth analytics; optional OAuth front for PO | Speculative schema ⚠️ | `packages/core/src/app/connectors/apimanagement_connector.py`, DA-56 |
| **SAP CAP** | Source of facts (OData v4 + XSUAA) | ✅ validated on BTP Trial | `packages/core/src/app/connectors/cap_connector.py` |
| **ABAP (ECC / S/4HANA)** | RFC source (logon validated on ABAP Cloud Developer Trial; `BAPI_IDOC_STATUS` not available there) | Partial ✅ | `packages/core/src/app/connectors/rfc_connector.py` |
| **SAP PO/PI** | Message Monitor via facade | Demo; non-public API ⚠️ | DA-56 |
| **SAP SuccessFactors EC** | `PerPerson` facts; replication state **not** read | Demo ⚠️ | DA-34 |
| **SAP Cloud ALM** | Complementary: CALM detects *what* failed, IIC explains *why* and *what to do*. CALM as an incident source is planned | Planned (DA-45 Kyma/CALM source) | Project decision record |
| **SAP Business AI / Joule** | IIC exposes A2A + MCP, the protocols agent ecosystems use, so it can act as a specialist skill for Joule-class orchestrators. Registration in SAP's agent catalogue is pending | Planned (DA-31) | `packages/core/src/app/a2a/agent_card.py`, `packages/core/src/app/mcp/server.py` |
| **SAP AI Core / Generative AI Hub** | Not an application dependency. The removed TCO study does not establish an economic preference; any new provider integration requires implementation and validation | Analysis | retired historical material (not validated evidence) |
| **SAP Build, ABAP Cloud, Datasphere, BDC** | No integration today | — | — |

**Architectural stance.** IIC complements SAP's portfolio rather than competing with it. It covers the gap between monitoring (Cloud ALM, CPI monitor) and resolution, works for non-BTP landscapes, and plugs into SAP-native agent ecosystems through open protocols (A2A, MCP, CloudEvents) instead of proprietary coupling.

## 7.5 Known integration limitations

| Limitation | Impact | Mitigation path |
|---|---|---|
| Most connectors not validated against real tenants | Real-mode behaviour may differ from mocks | Tenant validation per connector; mock scenarios mirror documented API shapes |
| Webhook authentication is an API key only (no HMAC signature or mTLS) | Origin of events not cryptographically proven | APIRule JWT / mTLS on Kyma; HMAC signature verification |
| No W3C trace context propagation | Cross-system traces stop at the IIC boundary | Accept and emit `traceparent` |
| The 10/min sync rate limit is per identity | Bulk callers must use the async or event path | By design |
| APIRule `noop` handler | Gateway-level auth absent; app-level auth only | Move to `jwt` with IAS/XSUAA (APIRule v2) |

# 04 — Architecture Vision

> **Review note.** The source-of-truth diagrams are in [ARCHITECTURE.md](../ARCHITECTURE.md). The run starts at the IIC shell via `app.sdk`; core internals remain in the compatibility workspace.

The views go from the outside in: context, containers, components, code, then runtime, deployment and data flow. Every diagram names the files it was derived from. The orchestration graph is the one view that is **generated from code** and checked by a test (`scripts/graph_diagram.py`, `tests/test_diagramas.py`); the others are reviewed by hand.

## 4.1 Context diagram

*Sources: `packages/core/src/app/main.py`, `packages/core/src/app/events/`, `packages/core/src/app/connectors/__init__.py`, `packages/core/src/app/llm/gateway.py`, `packages/core/src/app/mcp/server.py`, `packages/core/src/app/a2a/server.py`.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    subgraph USERS["People"]
        direction TB
        AN["Analyst"]
        RV["Reviewer / L3"]
        AD["Admin"]
    end
    subgraph CALLERS["Machine callers"]
        direction TB
        ITSM["ITSM / monitor<br/>webhook"]
        EMB["SAP Event Mesh<br/>Solace · AMQP 1.0"]
        AGT["AI agents<br/>MCP · A2A"]
    end
    IIC(["<b>Integration Incident Copilot</b>"])
    subgraph SOURCES["Systems of record"]
        direction TB
        SAPS["SAP: CPI · ECC/S4 RFC · PO/PI<br/>CAP · SuccessFactors · APIM · Ariba"]
        SAAS["ServiceNow · Salesforce · Workday"]
    end
    subgraph AI["AI services"]
        direction TB
        OLL["Ollama (local)"]
        CLD["OpenAI / Azure OpenAI<br/>allowlisted only"]
        WEB["DuckDuckGo<br/>opt-in, approved sites"]
    end
    subgraph OPS["Operations"]
        direction TB
        LF["Langfuse"]
        PG["Prometheus / Grafana"]
        SMTP["SMTP (Mailpit / Resend)"]
    end
    USERS --> IIC
    CALLERS --> IIC
    IIC --> SOURCES
    IIC --> AI
    IIC --> OPS
    classDef p fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef sys fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef src fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef ai fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef ops fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class AN,RV,AD,ITSM,EMB,AGT p
    class IIC sys
    class SAPS,SAAS src
    class OLL,CLD,WEB ai
    class LF,PG,SMTP ops
```

**Trust boundaries.** Everything that crosses into IIC (descriptions, logs, payloads, connector responses, RAG chunks, web results) is treated as **untrusted input**: it is sanitised by `packages/core/src/app/agent/nodes.py::sanitize_untrusted_input` and redacted by `packages/core/src/app/redaction.py::redact_pii_text` before it reaches a prompt. Everything that crosses out to an LLM is gated by the AI Gateway's sensitivity × origin policy.

## 4.2 C4 Level 2 — Containers

*Sources: `docker-compose.yml`, `deploy/kyma/`, `packages/core/src/app/config.py`.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    API["<b>API</b> · FastAPI/uvicorn<br/>REST · /mcp · /a2a · /events<br/>/admin · React SPA"]
    WRK["<b>Worker</b> · RQ<br/>async diagnoses & events"]
    DATA[("<b>State</b><br/>Qdrant — vectors + BM25<br/>PostgreSQL — incidents · registry<br/>Redis — queue · CB · dedup")]
    N4[("<b>Neo4j</b><br/>opt-in")]
    EXT["<b>External</b><br/>LLM providers<br/>source systems"]
    API --> DATA
    WRK --> DATA
    API -.-> N4
    API --> EXT
    WRK --> EXT
    classDef e fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef o fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef k fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef a fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef i fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef opt fill:#fffbe6,stroke:#c9a92b,color:#1a1a1a,stroke-dasharray: 4 3
    class API,WRK o
    class DATA k
    class N4 opt
    class EXT e
```

| Container | Technology | Protocol | Required? | Credentials |
|---|---|---|---|---|
| API | FastAPI, uvicorn, LangGraph, React SPA (served static) | HTTP | Yes | `X-API-Key`, A2A key, Event Mesh key, `ADMIN_API_KEY`, session cookie |
| Worker | Same image, `rq worker` | Redis | Only with `REDIS_URL` (async profile) | Redis password |
| Qdrant | Qdrant server | HTTP/gRPC | Yes for RAG; degrades to `[]` if down (DA-65) | Optional API key |
| PostgreSQL | PostgreSQL + Alembic (29 migrations) | TCP | Optional (`DATABASE_URL`): incidents, registry, admin | User/password; read-only role for Grafana (migration 013) |
| Redis | Redis | TCP | Optional; **required for >1 replica** (shared circuit breaker, dedup and A2A tasks) | `--requirepass` |
| Neo4j | Neo4j | Bolt | Opt-in (`GRAPH_RAG_ENABLED`) | User/password |
| LLM | Ollama / OpenAI / Azure OpenAI | HTTP | Only for non-rule cases | Fernet-encrypted credentials in the registry (DA-47) |
| Langfuse, Prometheus, Grafana | — | HTTP | Optional | Keys / read-only DB role |

## 4.3 C4 Level 3 — Components of the API container

*Sources: `packages/core/src/app/` package layout.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    EDGE["<b>Edge</b><br/>main.py · events/<br/>a2a/ · mcp/ · admin/<br/>auth · auth_guard · rate_limit"]
    ORCH["<b>Orchestration · agent/</b><br/>graph.py — admission · timeout<br/>supervisor.py — domain<br/>nodes.py — diagnosis · guardrails · evidence<br/>rules · escalation · prompts · state"]
    KNOW["<b>Knowledge</b><br/>rag/retriever · ingest<br/>rag/graph_store<br/>ontology/"]
    AIL["<b>AI control · llm/</b><br/>gateway · routing<br/>budget · factory · failures"]
    INT["<b>Integration</b><br/>connectors/ · contracts/<br/>circuit_breaker"]
    PERS["<b>Persistence & protection</b><br/>services/ · db · admin/crypto<br/>redaction · validation/pii"]
    EDGE --> ORCH
    ORCH --> KNOW
    ORCH --> AIL
    ORCH --> INT
    ORCH --> PERS
    AIL --> INT
    classDef e fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef o fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef k fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef a fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef i fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef p fill:#fdeeee,stroke:#b35c5c,color:#1a1a1a
    class EDGE e
    class ORCH o
    class KNOW k
    class AIL a
    class INT i
    class PERS p
```

## 4.4 Code-level representation: the orchestration graph

*Generated from `packages/core/src/app/agent/graph.py::build_graph`. Default form (`GRAPH_RAG_ENABLED=false`).*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    S(["run_diagnosis"]) --> SUP["supervisor<br/>classify_domain"]
    SUP --> CON["connector<br/>fetch(identifier)"]
    CON --> RET["retrieve<br/>hybrid + rerank"]
    RET -->|sap| SD["sap_diagnose"]
    RET -->|saas| SA["saas_diagnose"]
    RET -->|generic| GD["generic_diagnose"]
    SD --> REP["report"]
    SA --> REP
    GD --> REP
    REP --> E(["DiagnosisResponse<br/>+ escalation + record"])
    classDef n fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef t fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    class SUP,CON,RET,SD,SA,GD,REP n
    class S,E t
```

Variants decided **once, when the graph is built** (not on every run):

| Flag | Change to the graph |
|---|---|
| `GRAPH_RAG_ENABLED=true` | `retrieve → graph_enrich → {specialist} → graph_write → report` |
| `ONTOLOGY_ENRICHMENT_ENABLED=true` | `ontology_enrich` runs before `report`; follows `graph_write` if GraphRAG is active (DA-64). |
| Nonempty `DOMAIN_PLUGINS` with loaded plugins | `domain_tools` runs between connector and retrieval (DA-94). |
| `CHECKPOINTING_ENABLED=true` | Graph compiled with `PostgresSaver`; specialists may `interrupt()` for HITL (DA-69/75) |

Each specialist node runs the same internal sequence: **rule engine → escalation pre-check → (HITL or) ReAct LLM via gateway → guardrails → evidence**. In the base IIC, specialist personas shape the prompt. Configured domain plugins can also add pre-retrieval findings and prompt context. Personas are defined (`packages/core/src/app/agent/prompts.py::PERSONAS`).

## 4.5 Runtime architecture

*Sources: `packages/core/src/app/agent/graph.py::run_diagnosis`, `packages/core/src/app/agent/nodes.py::_run_diagnosis_agent`, `packages/core/src/app/llm/gateway.py::invoke_via_gateway`.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","actorBkg":"#dce9f7","actorBorder":"#3d6a99","noteBkgColor":"#fff5e6","noteBorderColor":"#c98a2b","fontSize":"12px"}}}%%
sequenceDiagram
    autonumber
    actor C as Client
    participant RD as run_diagnosis
    participant SUP as supervisor
    participant CON as connector
    participant RET as retrieve
    participant DIA as specialist
    participant GW as AI Gateway
    participant LLM as LLM
    participant PG as Postgres
    C->>RD: IncidentRequest
    Note over RD: semaphore(4) · timeout 180 s · incident_id
    RD->>SUP: state
    SUP-->>RD: agent_domain (code)
    RD->>CON: fetch(identifier)
    CON-->>RD: ConnectorResult (real · mock · fallback · error)
    RD->>RET: description + connector message
    RET-->>RD: hits (calibrated rerank)
    RD->>DIA: state
    alt rule matches
        DIA-->>RD: deterministic diagnosis (no LLM)
    else weak evidence (escalation pre-check)
        DIA-->>RD: HITL pending / interrupt (no LLM)
    else otherwise
        DIA->>GW: sanitised + redacted prompt
        GW->>GW: sensitivity × origin · budget · circuit
        GW->>LLM: eligible provider only
        LLM-->>GW: DiagnosisModel (ReAct ≤ 8 steps)
        GW-->>DIA: response + provenance
        DIA->>DIA: guardrails (caps · cited-source check)
        DIA-->>RD: diagnosis
    end
    RD->>RD: report · evidence · escalation
    RD->>PG: record_incident (best-effort, Fernet)
    RD-->>C: DiagnosisResponse
```

## 4.6 Deployment architecture

Three deployment targets share **one image** (multi-stage `Dockerfile`: `node:22-slim` builds the SPA, `python:3.12.15-slim` builds the app, non-root `appuser`).

| Target | Definition | What it proves | Status |
|---|---|---|---|
| **Local / Compose** | `docker-compose.yml` with profiles: default (`api`, `qdrant`), `observability` (`postgres`, `grafana`, `reporter`), `async` (`redis`, `worker`), `graphrag` (`neo4j`), `container-ollama`, `mailpit`, `messagepit`. Ports bound to 127.0.0.1 | Developer and demo path; CI `compose-smoke` job | ✅ 📏 CI |
| **Generic Kubernetes (k3d)** | `deploy/local/` overlay on top of `deploy/kyma/` (adds Qdrant and Redis), `scripts/k3d-validate.sh` | The Kyma bundle works unchanged on real Kubernetes | ✅ 📏 `docs/EVIDENCIA_K3D_2026-10-18.md` |
| **SAP BTP Kyma** | `deploy/kyma/`: Namespace, Deployment (API, 2–6 pods via HPA), worker, Service, APIRule, ConfigMap, Secret example, kustomization | Target production platform | ⚠️ Not applied: Kyma access pending |

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    NET(["Internet"]) --> AR["APIRule<br/>(app-level auth)"] --> SVC["Service :80"]
    subgraph NS["namespace integration-incident-copilot"]
        direction LR
        SVC --> POD["API pods 2–6<br/>HPA cpu 70%<br/>/ready · /health"]
        WK["worker · RQ"]
        CM["ConfigMap<br/>gpt-4o-mini + azure fallback<br/>cloud_with_dlp · fastembed"]
        SEC["Secret<br/>keys · REDIS_URL"]
    end
    subgraph PRE["Provisioned separately"]
        direction TB
        QDK[("Qdrant")]
        RDK[("Redis")]
    end
    POD --> QDK
    POD --> RDK
    WK --> RDK
    POD -->|public| OAI["OpenAI"]
    POD -->|confidential| AZ["Azure OpenAI<br/>allowlisted"]
    classDef k fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef d fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef x fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    class AR,SVC,POD,WK,CM,SEC k
    class QDK,RDK d
    class NET,OAI,AZ x
```

Known deployment trade-offs, stated in `docs/ARCHITECTURE.md`: the Kyma Secret has no `DATABASE_URL`, so that profile lacks SQL incident records and DB-backed admin operations. The APIRule uses `noop` because authentication is enforced in the application (moving to JWT with IAS/XSUAA is open). With `SENSITIVITY_DEFAULT=confidential`, almost all traffic goes to Azure OpenAI, the allowlisted fallback, so model evaluation has to target that deployment.

## 4.7 Data flow architecture

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    IN["Incident text<br/>logs · payload"] --> V["Validate<br/>Pydantic limits"]
    V --> CLS["Classify sensitivity<br/>default confidential"]
    SRCD["Connector data"] --> SAN
    CH["RAG chunks"] --> SAN
    WR["Web results"] --> SAN
    CLS --> SAN["Sanitise untrusted<br/>+ redact PII"]
    SAN --> PR["Prompt<br/>top-1 chunk"]
    PR --> GWD{"Gateway policy<br/>sensitivity × origin"}
    GWD -->|allowed| LLMD["LLM"]
    GWD -->|denied| ERR["PolicyViolationError"]
    LLMD --> GRD["Guardrails<br/>+ evidence"]
    GRD --> RESP["Response"]
    GRD --> ENC["Fernet encrypt<br/>evidence_json"] --> PGD[("incidents")]
    SAN -.-> LFM["Langfuse<br/>mask=redact_pii_deep"]
    classDef s fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef g fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef d fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef r fill:#fdeeee,stroke:#b35c5c,color:#1a1a1a
    class IN,SRCD,CH,WR,V,PR,RESP s
    class CLS,SAN,GWD,GRD g
    class ENC,PGD,LFM,LLMD d
    class ERR r
```

| Data | Enters at | Protection on the way | Stored where | At rest |
|---|---|---|---|---|
| Incident description/logs/payload | Edge | Length limits, sanitisation, PII redaction | `incidents.description` (redacted), Langfuse (masked) | Postgres; evidence Fernet-encrypted |
| Connector response | `connector_node` | Sanitised; drives sensitivity = confidential when real | Evidence list | Inside `evidence_json` (encrypted) |
| Knowledge documents | `packages/core/src/app/rag/ingest.py` | Deterministic IDs; embedding identity guard | Qdrant collections | Qdrant volume |
| LLM credentials | `/admin/api/credentials` | Never echoed back | `llm_credentials` | Fernet (`LLM_CREDENTIALS_MASTER_KEY`) |
| Checkpoints (opt-in) | LangGraph | `RedactingCheckpointMixin` | Postgres (`PostgresSaver`) | Redacted JSONB |

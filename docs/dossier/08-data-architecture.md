# 08 — Data Architecture

> **Review note.** DA-86 admin routes record knowledge versions and switch the active SQL flag. The inspected handler does not rebuild Qdrant. DA-82 deployment rollback remains schema-only. A `tenant_id` field supports correlation and filtering; authenticated tenant isolation remains a separate requirement. [Admin implementation](../../packages/core/src/app/admin/routes.py).

IIC uses **polyglot persistence**: each store backs one workload, and every store except Qdrant is optional. The data model splits into five domains: **operational records**, **knowledge**, **coordination state**, **governance/registry** and **telemetry**.

## 8.1 Datastore overview

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    SRC["<b>Git-versioned sources</b><br/>sample_docs/ · error_codes.ttl<br/>skills/*.yaml · eval/"]
    KN[("<b>Knowledge</b><br/>Qdrant: sap_incident_docs<br/>sap_reference_library<br/>Neo4j (opt-in): graph · SKOS")]
    OPS[("<b>Operational & governance</b><br/>PostgreSQL: incidents · system_contracts<br/>llm_* · web_users · integration_systems")]
    CO[("<b>Coordination</b><br/>Redis: queue · CB · dedup<br/>A2A tasks · auth guard")]
    TL[("<b>Telemetry</b><br/>Langfuse · Prometheus")]
    SRC -->|ingest| KN
    KN ~~~ OPS ~~~ CO ~~~ TL
    classDef e fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef o fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef k fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef a fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef i fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef opt fill:#fffbe6,stroke:#c9a92b,color:#1a1a1a,stroke-dasharray: 4 3
    class SRC e
    class KN,OPS,CO,TL k
```

| Store | Workload | Why this technology | Why not another | Scalability characteristics | Required |
|---|---|---|---|---|---|
| **Qdrant** | Hybrid retrieval: dense vectors + sparse BM25 with server-side RRF fusion, payload filters | Native sparse+dense hybrid in one query; keyword payload indexes; light single binary; same server locally and on K8s | **pgvector:** no native BM25/sparse fusion, so a second engine would be needed for exact error codes (`IDoc status 51`, `HTTP 401`). **Elasticsearch/OpenSearch:** heavier to operate for a ~15k–30k-chunk corpus. **Managed vector DBs:** conflict with self-hosted sovereignty | Horizontal via sharding/replicas; corpus today is small (70 points curated on k3d; ~29k chunks in the reference library) | Yes (degrades to `[]`) |
| **PostgreSQL** | Incident records with provenance, append-only contract baselines, admin registry, budget ledger, metrics tables, checkpoints | ACID, JSONB, triggers (append-only), mature Alembic migrations, Grafana-native, TimescaleDB-compatible | **MongoDB:** no transactional guarantees across registry tables, weaker fit for triggers and Grafana SQL. **SQLite:** no concurrent multi-pod writes | Vertical first; read replicas for Grafana; partitioning by `created_at` when volume requires | Optional (`DATABASE_URL`) |
| **Redis** | RQ queue, distributed circuit breaker, event idempotency, A2A task store, authentication-failure counters and session revocation. HTTP request-rate limiter storage is per process | Atomic `SET NX EX`, TTLs, the de-facto RQ backend, sub-millisecond | **RabbitMQ/Kafka for the queue:** heavier, and still require a separate store for CB/dedup. **Postgres advisory locks:** couple coordination to the DB's availability | Single primary is enough at this scale; Redis Cluster/Sentinel for HA | Optional; **mandatory for >1 replica** |
| **Neo4j** | Incident ↔ interface ↔ system ↔ root-cause graph; verified causes; SKOS hierarchy | Path queries ("incidents on the same interface verified as X") are natural in Cypher | **Relational recursive CTEs:** workable but verbose for multi-hop traversal. **RDF triplestore:** chosen for the taxonomy file (rdflib), not for operational history | Causal-cluster in Enterprise; community single node here | Opt-in |
| **Langfuse** | LLM traces and scores | Purpose-built LLM observability, masking hook | Generic APM lacks prompt/score semantics | External service | Optional |
| **Files (Git)** | Curated playbooks, SKOS TTL, skills YAML, eval datasets, coverage YAML | Reviewable, versioned with the code, testable by gates | A CMS would break the docs/code coupling enforced by gates | N/A | Yes |

## 8.2 Logical model — PostgreSQL

*Sources: `packages/core/src/app/services/incident_repository.py`, `packages/core/src/app/admin/models.py`, `packages/core/src/app/contracts/baseline.py`, `app/models/*_orm.py`, `alembic/versions/`.*

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"11px"}}}%%
erDiagram
    INCIDENTS {
        uuid id PK
        string trace_id
        string interface_type
        string connector_source_system
        string agent_domain
        float evidence_strength
        float model_confidence
        float diagnosis_confidence
        string llm_provider_used
        string prompt_version
        string prompt_digest
        bool should_escalate
        float cost_usd
        int latency_ms
        jsonb evidence_json "Fernet"
        string sensitivity_level
        string tenant_id
        datetime verified_at
        bool diagnosis_correct
    }
    INTEGRATION_SYSTEMS {
        string system_key
        string connector_type
        string vendor
        string environment
    }
    SYSTEM_CONTRACTS {
        string system_key
        string fingerprint
        string observation_status
        datetime observed_at "append-only"
    }
    LLM_MODELS {
        string model_id
        string provider_origin
    }
    LLM_CREDENTIALS {
        string provider_origin
        string encrypted_key "Fernet"
        string tenant_id
    }
    LLM_USAGE {
        string provider_origin
        string model_id
        int tokens_in
        int tokens_out
        float cost_usd
    }
    LLM_BUDGET_LEDGER {
        string incident_id
        float estimated_cost_usd
        float actual_cost_usd
        float deviation_ratio
    }
    WEB_USERS {
        string username
        string status
    }
    WEB_SEARCH_SOURCES {
        string interface_type
        bool enabled
    }
    KNOWLEDGE_DOCUMENT_VERSIONS {
        string document_id
        int version
    }
    INTEGRATION_SYSTEMS ||..o{ INCIDENTS : "correlated by system_key (DA-50)"
    INTEGRATION_SYSTEMS ||..o{ SYSTEM_CONTRACTS : "baseline per system"
    LLM_MODELS }o..|| LLM_CREDENTIALS : "same provider_origin"
    LLM_MODELS ||..o{ LLM_USAGE : metered
```

Relationships are drawn dotted on purpose. **Correlation is logical, not enforced by foreign keys**: `system_contracts` is append-only with no FK (invariant 16), and incident ↔ system correlation is computed and fails closed on ambiguity (DA-50). Keeping incidents writable even when the catalogue is incomplete was a deliberate trade-off.

| Table group | Tables | Notes |
|---|---|---|
| Operational | `incidents`, `system_contracts` | `evidence_strength` is FLOAT (migration 002, invariant 22); `system_contracts` append-only by trigger (migration 011) |
| Registry (DA-46/47/72) | `llm_models`, `llm_credentials`, `llm_runtime_config` | Credentials Fernet-encrypted; canonical provider origin (migration 012) |
| FinOps (DA-48/67/70) | `llm_usage`, `llm_budget_ledger`, `llm_requests`, `llm_tokens`, `llm_cost`, `llm_call_latency` | Real `usage_metadata`, not estimates |
| Admin (DA-49/55/57/86) | `integration_systems`, `web_users`, `web_search_sources`, `knowledge_document_versions` | Two-step user activation |
| Experiments | `prompt_versions`, `ab_experiments` | Prompt provenance and A/B infrastructure |
| Deployment (DA-82) | `snapshot_table`, `rollback_log` | **Schema only**; endpoint removed until a real rollback mechanism exists |
| Checkpoints (DA-69) | LangGraph `PostgresSaver` tables | Opt-in; PII redacted before `put` |

Physical design: 38 indexed columns or explicit indexes across the ORM models; schema evolution through Alembic. Grafana reads through a **read-only role** (migration 013).

## 8.3 Knowledge stores

### Qdrant collections

| Collection | Content | Search | Payload indexes | IDs |
|---|---|---|---|---|
| `sap_incident_docs` (curated tier) | 15 playbooks in `data/sample_docs/`, chunked 500/50 | Hybrid dense + BM25 (`Qdrant/bm25`), RRF, prefetch 20 per leg | `source`, `document_id` (keyword) | `uuid5(document_id::chunk::i)`: idempotent upsert, no delete-before-insert |
| `sap_reference_library` (floor tier) | Third-party SAP manuals (~29k chunks, local only, not versioned) | Dense only; fallback threshold 0.665 | same | same |

**Embedding identity is part of the data contract.** `ollama/nomic-embed-text` produces 768 dimensions, `fastembed/BAAI/bge-small-en-v1.5` produces 384. Changing the backend means re-ingesting. `packages/core/src/app/rag/embedding_guard.py` and `data/index_manifest.json` (`packages/core/src/app/rag/index_manifest.py`) detect a mismatch instead of returning silently wrong neighbours (DA-45). Ingestion state is tracked by content hash, so a renamed file is not re-embedded and an edited one is.

### Neo4j graph model (opt-in)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    I(["Incident"]) -->|AFFECTS| F(["Interface<br/>type · identifier"])
    F -->|RUNS_ON| S(["System"])
    I -->|HAS_ROOT_CAUSE_IN| D(["Document"])
    I -->|"VERIFIED_AS<br/>verified_by · verified_at"| R(["RootCause"])
    classDef n fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef v fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class I,F,S,D n
    class R v
```

Graph upserts use `MERGE` to match or create nodes and relationships (`packages/core/src/app/rag/graph_store.py`). The **verification edge is written only by an explicit human/system call** (`packages/core/src/app/rag/graph_store.py::verify_incident`), never inferred from scores. That separation lets prompts distinguish *explicitly verified historical cause* from *unconfirmed hypothesis* (DA-28).

### SKOS taxonomy

`packages/core/src/app/ontology/error_codes.ttl` defines 28 error concepts in categories (authorization, connectivity, message format, …), loaded with rdflib, with a hardcoded fallback (`packages/core/src/app/agent/ontology_loader.py`). It feeds the rule engine today. Ontology-aware retrieval is experimental (audit R5).

## 8.4 Coordination state — Redis keys

| Prefix | Purpose | TTL | Failure mode if Redis is down |
|---|---|---|---|
| `events:seen:<key>` | Event idempotency (processing lease → done) | 24 h after completion | Falls back to an in-process claim; a warning when replicas > 1 |
| `cb:<namespace>:<key>` | Circuit breaker state (`llm`, `conn`) | cooldown × 10 | In-memory breaker per process |
| `a2a:task:<id>` | A2A task store | 24 h | In-memory store (single replica only) |
| `rq:*` | Queue, jobs, `FailedJobRegistry` | RQ defaults | Async endpoints return 503; webhook uses `BackgroundTasks` (dev) |
| Rate-limit and auth-guard keys | slowapi buckets, failed-login counters, revoked sessions | per window | Per-process counters |

## 8.5 Data protection

| Control | Scope | Evidence |
|---|---|---|
| PII redaction (regex: e-mail, CPF/CNPJ, bearer tokens, passwords in JSON/YAML/ENV/XML, invisible characters) | Before prompts, Langfuse, Neo4j, `incidents.description`, checkpoints | ✅ `packages/core/src/app/redaction.py::redact_pii_text`, `packages/core/src/app/redaction.py::redact_pii_deep`; DA-30 |
| NER-based PII detection (spaCy, regex fallback) | Intended for free text | ⚠️  exists but is not called by the pipeline; spaCy absent from `uv.lock` (IIC-AUD-206) |
| Encryption at rest (Fernet) | `incidents.evidence_json`, `llm_credentials` | ✅ `packages/core/src/app/admin/crypto.py`; migration 009; DA-47/60 |
| Startup enforcement | With `DATABASE_URL` set, the app refuses to start without `LLM_CREDENTIALS_MASTER_KEY` | ✅ `packages/core/src/app/main.py::_ensure_evidence_key_configured` |
| Least privilege | Grafana read-only DB role | ✅ migration 013 |
| Sensitivity tagging | `sensitivity_level`, `pii_detected`, `redaction_applied` persisted per incident | ✅ `incidents` columns |
| Tenant tagging | `tenant_id` on incidents and credentials | ⚠️ Columns exist; the API accepts `tenant_id` but the pipeline ignores it (IIC-AUD-208) |

## 8.6 Retention, archival and backup

| Data | Retention today | Status |
|---|---|---|
| Event idempotency keys | 24 h | ✅ |
| A2A tasks | 24 h | ✅ |
| Ontology feedback records | 7 days (`FEEDBACK_TTL_DAYS`) | ✅ |
| Unverified GraphRAG hypotheses | Pruned by `prune_ungrounded_hypotheses`; verified incidents never deleted | ✅ |
| `incidents`, usage and cost tables | **Unbounded** | ⚠️ Gap: needs a retention policy (e.g. 13 months online, then archive) and a deletion job |
| Backups (Postgres, Qdrant, Neo4j) | Not defined; Qdrant can be rebuilt from Git-versioned sources (curated tier) | ⚠️ Gap: no RPO/RTO, no backup automation |

**Rebuildability as a partial DR strategy.** The curated knowledge (playbooks, taxonomy, skills) lives in Git, and ingestion is idempotent, so the curated Qdrant collection can be rebuilt from scratch. Only operational history (incidents, verifications, usage) needs a real backup, and none exists yet.

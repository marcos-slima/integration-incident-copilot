# 16 — Resilience, Fault Isolation & Recovery

> **Review note.** RQ has retry and failure tracking. Broker dead-letter behavior depends on broker configuration. Redis fallback can lose cross-replica coordination; local rate-limit buckets remain per process. [Queue](../../packages/core/src/app/queue.py) · [AMQP consumer](../../packages/core/src/app/events/amqp_consumer.py).

**Principle:** *fail-soft for availability, fail-closed for security.* A dependency outage degrades the answer and never leaks data or bypasses policy.

## 16.1 Failure-mode analysis per dependency

| Dependency fails | Detection | Behaviour | User-visible effect | Evidence |
|---|---|---|---|---|
| **Qdrant** | Exception in retrieval (`ResponseHandlingException`) | Retrieval returns `[]`; rules and connector facts continue; guardrails cap confidence | Lower-confidence answer, or HITL | `tests/test_da65_rag_degradation.py`; DA-65 |
| **Primary LLM** (transport) | Typed failure (DA-68) | Circuit opens (3 failures / 30 s), backoff, next **eligible** provider | Same answer from another provider, or explicit error | `tests/test_llm_gateway.py`; DA-20/41/68 |
| **Every eligible LLM** | No candidate | `PolicyViolationError` / failure surfaced; **no silent cloud fallback** for confidential data | Explicit error; rules still answer known errors | DA-26/43 |
| **LLM returns garbage** | Structured output fails | Schema-less retry → regex JSON → `_fallback_diagnosis` | Low-confidence answer | `tests/test_nodes_structured_output.py` |
| **LLM context/output/budget limits** | Typed classes | No retry (retrying cannot help); stop and report | Explicit error | `packages/core/src/app/llm/failures.py` |
| **Connector / source system** | 5xx, 429, network | Connector circuit (5 / 30 s); `ConnectorResult(status="error", is_fallback=True)`; 401/403 never open the circuit | Diagnosis without system facts, confidence cap 0.4 | `tests/test_connector_circuit_breaker.py` |
| **Neo4j** | `DriverError`, `TransientError` | GraphRAG enrich/write skipped; other Neo4j errors propagate (bugs are not hidden) | No history in the prompt | `tests/test_nodes_graph_degradation.py`; DA-21 |
| **Redis** | Connection error | In-memory circuit, idempotency and task store per process; async API returns 503; warning when replicas > 1 | Works for single replica; weaker guarantees with many | DA-41; `packages/core/src/app/events/idempotency.py` |
| **PostgreSQL** | Write error | `record_incident` best-effort; diagnosis still returned | No record of that incident | `packages/core/src/app/services/incident_recorder.py` |
| **Langfuse** | Client error / absent | `observe_span` no-op | None | `packages/core/src/app/agent/nodes.py` |
| **Graph run hangs** | 180 s watchdog | Error to the caller; slot released only when the thread ends ⚠️ | Timeout error | `tests/test_graph_timeout.py` |
| **Overload** | Semaphore exhausted | 503 + `Retry-After` | Client retries later | `packages/core/src/app/main.py` |
| **Pod crash / bad deploy** | Liveness / readiness | Restart; pod out of the Service while `/ready` = 503; rolling update keeps old pods | Expected to reduce disruption when healthy replicas are available; validate under the target rollout | `deploy/kyma/deployment.yaml` |
| **Event processing fails** | Worker exception | Idempotency claim released; RQ retry 3× (10 s / 60 s / 300 s) → `FailedJobRegistry`; AMQP MODIFIED → REJECTED → DMQ after 3 redeliveries | Delayed diagnosis | `packages/core/src/app/queue.py`, `packages/core/src/app/events/amqp_consumer.py` |

## 16.2 Fault-isolation mechanisms

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    RL["Rate limit<br/>per identity"] --> BH["Bulkhead<br/>4 slots / pod<br/>503 Retry-After"]
    BH --> TO["Timeouts<br/>conn 10–20 s<br/>LLM 90 s · graph 180 s"]
    TO --> CB["Circuit breakers<br/>per provider<br/>per system"]
    CB --> FB["Fallbacks<br/>eligible provider<br/>[] retrieval · rules"]
    FB --> Q["Queue + retry<br/>DLQ"]
    classDef r fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class RL,BH,TO,CB,FB,Q r
```

## 16.3 Graceful degradation ladder

| Level | Available | Answer quality |
|---|---|---|
| L0 — all healthy | Connector facts + RAG + rules + LLM (+ graph history) | Full |
| L1 — Qdrant or Neo4j down | Connector + rules + LLM | Lower confidence, more HITL |
| L2 — all LLMs unavailable/ineligible | Connector + RAG + rules | Known errors answered; others explicit error / HITL |
| L3 — source system down | RAG + rules + LLM on the description | Capped at 0.4 for fallback data |
| L4 — Redis down | Single-replica guarantees | Duplicates possible across pods ⚠️ |

## 16.4 Single points of failure

| SPOF | Today | Mitigation |
|---|---|---|
| Local inference host (workstation) | Single node | Cloud fallback for eligible data; second node; managed endpoint |
| RQ worker | 1 replica | Scale workers; KEDA on queue length |
| Redis (Kyma) | Single instance, external | Managed Redis with replica / Sentinel |
| Qdrant (Kyma) | Single instance, external | Replicated collection; re-buildable from Git (curated tier) |
| Postgres | Not in Kyma profile; single in Compose | Managed HA Postgres |
| Maintainer | One person | Documentation as evidence, invariants and gates (bus-factor mitigation, not a cure) |

## 16.5 Backup, disaster recovery, RTO/RPO

⚠️ No backup automation or DR plan exists. Proposed targets for a pilot:

| Data | Rebuildable? | Proposed RPO | Proposed RTO | Mechanism |
|---|---|---|---|---|
| Curated knowledge (Qdrant `sap_incident_docs`) | Yes, from Git + idempotent ingestion | 0 (source in Git) | < 30 min | Re-ingest job |
| Reference library | Yes, from local sources (not in Git) | 24 h | < 4 h | Snapshot + source archive |
| `incidents`, verifications, usage, registry | No | 1 h | < 4 h | Managed Postgres PITR |
| Neo4j graph | Partly (verifications also in `incidents`) | 24 h | < 4 h | Nightly dump |
| Redis | Ephemeral by design | n/a | minutes | Recreate; idempotency window loss accepted |
| Configuration and IaC | Yes, Git | 0 | < 1 h | `kubectl apply -k` |

## 16.6 Resilience verification

| Done | Not yet |
|---|---|
| Unit/integration tests for every degradation path above | Chaos experiments on k3d (kill Qdrant/Redis/Ollama under load) |
| k3d rollout and readiness gating | Failover drill with a real cloud fallback |
| CI smoke against real Qdrant, Neo4j, Postgres | DR restore test |

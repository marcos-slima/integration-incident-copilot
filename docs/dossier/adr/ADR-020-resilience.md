# ADR-020 — Resilience: Fail-Soft for Availability, Fail-Closed for Security, Typed Failure Handling

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-20, DA-21, DA-35, DA-41, DA-65, DA-68, DA-69, connector contract (DA-59) | ADR-013, ADR-019 |

## Context

IIC depends on up to eight external services (LLM providers, Qdrant, Neo4j, Redis, Postgres, Langfuse, source systems, brokers). Lessons recorded:

- Broad `except` clauses would hide real bugs behind fallbacks. A malformed JSON response or a Cypher syntax error is **our** defect, not an outage (DA-20/21).
- `/health` originally always probed Ollama, so pods using OpenAI stayed NotReady forever (DA-39).
- A Qdrant outage made `/diagnose` fail even though rules could still answer (DA-65).

## Decision

1. **Classify failures** into a closed taxonomy (`transient`, `rate_limited`, `unavailable`, `timeout`, `context_limit`, `output_limit`, `budget_exhausted`, `validation_error`, `quality_failure`). Only the first four are retried, with backoff and failover.
2. **Fallback only on transport/availability failures**; application errors always propagate. Neo4j degradation is limited to `(DriverError, TransientError)`.
3. **Circuit breakers** per LLM provider and per source system (Redis-shared). 401/403 never open a circuit.
4. **Graceful degradation** of optional knowledge sources (Qdrant → `[]`, Neo4j → skip), with confidence caps reflecting the missing evidence.
5. **Fail-closed for security** even during outages: no eligible provider ⇒ explicit error, never a non-allowlisted cloud.
6. **Provider-aware readiness** probing only configured dependencies; liveness separate.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Typed failures, transport-only fallback, circuits, degradation, fail-closed security | Chosen |
| B | Catch-all fallback on any exception | Rejected in DA-20/21 (masks bugs) |
| C | Fail fast on any dependency outage | Dossier analysis; poor availability |
| D | Retry everything with backoff | Rejected in DA-68 (context/budget errors cannot be fixed by retrying) |
| E | Fallback to any provider during outages | Rejected in DA-26/43 (leak risk) |

## Evaluation Criteria

Availability of useful answers · Bug visibility · Data-protection guarantees under failure · Cost of retries · Operational clarity.

## Selected Option

**A.**

## Rationale

- Distinguishing *outage* from *bug* is the core of the design: outages degrade, bugs surface.
- Retrying a non-retryable class only burns budget and latency; a closed taxonomy makes the policy explicit and testable.
- Availability never outranks sovereignty.

## Trade-offs

| Gained | Given up |
|---|---|
| Useful answers in degraded modes | Answers with lower confidence and more HITL during outages |
| Visible defects | Some requests fail that a permissive fallback would have "answered" |
| No leak under failure | Explicit errors when no eligible provider exists |

## Consequences

- Degradation ladder L0–L4 (chapter 16) is a direct result of these rules.
- Graph watchdog (180 s) bounds client wait, but cannot cancel the worker thread (TD-05).

## Risks

- No chaos experiments or DR drills yet; no backups (chapter 16).
- Single local inference host and single worker are SPOFs.

## Evidence

- ✅ `packages/core/src/app/llm/failures.py::classify_failure`, `packages/core/src/app/llm/factory.py::TRANSPORT_FAILURE_EXCEPTIONS`, `packages/core/src/app/circuit_breaker.py`, `packages/core/src/app/connectors/base.py::circuit_breaker_guard`
- ✅ `tests/test_llm_failures.py`, `tests/test_llm_factory.py`, `tests/test_da65_rag_degradation.py`, `tests/test_nodes_graph_degradation.py`, `tests/test_connector_circuit_breaker.py`, `tests/test_graph_timeout.py`
- 📏 k3d: readiness gating during rollout

## Revisit Criteria

- Pilot SLOs defined → chaos tests (kill Qdrant/Redis/Ollama under load) and failover drills as release criteria.
- Async LLM client with cancellation available → replace the thread watchdog.
- Multi-region → regional failover of inference and stores.

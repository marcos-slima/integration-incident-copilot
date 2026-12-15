# ADR-019 — Scalability: Stateless API Replicas, Shared State in Redis, Bulkheads, Queue-Based Load Levelling

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-24 (HPA), DA-41, P1.1–P1.3 review (idempotency, A2A task store, rate-limit identity), DA-23 update (async) | ADR-005, ADR-017, ADR-020 |

## Context

Event bursts (cascading integration failures) multiply concurrent LLM calls. Several state holders were in memory per process: circuit breaker, idempotency set, A2A task store, rate-limit buckets. With more than one replica they behaved inconsistently: each pod had its own open/closed circuit and duplicate events were processed twice. The synchronous rate limit (10/min) would reject most of a burst.

## Decision

- **API pods are stateless** and scale with an HPA (2–6, CPU 70 %).
- **Cross-replica state lives in Redis** with namespaced keys (`cb:`, `events:seen:`, `a2a:task:`, `rq:`) and an **in-memory fallback** for single-replica/dev use.
- **Bulkhead per process:** 4 concurrent graph invocations; excess → 503 + `Retry-After`.
- **Bursts go through the queue** (async API, events → RQ workers).
- **Request rate limits** use a valid A2A key, valid REST key or client IP. SlowAPI request buckets are per process. Authentication-failure counters can use Redis.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Stateless replicas + Redis shared state + bulkhead + queue | Chosen |
| B | Vertical scaling of a single instance | Dossier analysis |
| C | Sticky sessions to keep in-memory state | Dossier analysis |
| D | Database (Postgres) for shared coordination state | Dossier analysis |
| E | Unlimited concurrency with request queuing in uvicorn | Previous behaviour; piled up slow LLM calls |

## Evaluation Criteria

Correctness across replicas · Behaviour under bursts · Simplicity · Dependency on optional infrastructure · Cost per replica.

## Selected Option

**A.**

## Rationale

- Redis provides atomic primitives (`SET NX EX`, hashes with TTL) with sub-millisecond latency, and it is already the queue backend.
- A bounded bulkhead with an explicit 503 is better than unbounded queuing of 20–60 s LLM calls; clients can retry or use the async path.
- In-memory fallbacks keep "clone and run" true, and a warning appears when replicas > 1 without Redis.

## Trade-offs

| Gained | Given up |
|---|---|
| Consistent behaviour across pods | Redis becomes required for multi-replica correctness |
| Predictable latency under load | Explicit rejections (503) the client must handle |
| Burst absorption | Async results require polling |

## Consequences

- Throughput is ultimately bounded by **LLM provider capacity** and **worker count** (one worker today).
- Per-diagnosis budget stays in memory, which is valid because one diagnosis runs on one replica (TD-06).

## Risks

- No recorded load test; the 10×/100×/1,000× analysis is derived, not measured (chapter 15).
- Each replica pays ~1.5 GiB for in-pod models.

## Evidence

- ✅ `deploy/kyma/hpa.yaml`, `packages/core/src/app/circuit_breaker.py`, `packages/core/src/app/events/idempotency.py`, `packages/core/src/app/a2a/task_store.py`, `packages/core/src/app/rate_limit.py`, `packages/core/src/app/agent/graph.py` (`_graph_invoke_semaphore`)
- ✅ `tests/test_a2a_task_store.py`, `tests/test_idempotency.py`
- 📏 k3d: HPA 1→2 replicas under load (398 %/70 % CPU)

## Revisit Criteria

- Sustained load beyond ~10× baseline → worker autoscaling on queue depth (KEDA), a dedicated inference tier, and **incident deduplication before diagnosis**.
- Reranker CPU becomes the bottleneck → extract it as a shared (GPU) service.
- Multi-region requirement → per-region Redis and queue; global dedup strategy.

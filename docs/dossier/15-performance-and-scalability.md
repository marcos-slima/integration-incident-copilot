# 15 — Performance & Scalability

> **Review note.** Concurrency limits come from the runtime and manifests. The 10×/100×/1,000× numbers are planning scenarios. The local SlowAPI limiter uses per-process storage. [Graph](../../packages/core/src/app/agent/graph.py) · [Rate limiter](../../packages/core/src/app/rate_limit.py).

> **Honesty note.** No load test has produced recorded results yet: the harness `packages/core/src/app/scripts/load_test.py` (DA-88) exists, but no run is on file. The figures below are either **measured** (📏, source cited) or **derived** (🧮, the formula and assumptions are stated). Derived figures are planning estimates to be replaced by measurements.

## 15.1 Where the time goes

| Stage | Cost driver | Reference figure | Kind |
|---|---|---|---|
| Edge, validation, supervisor | CPU, trivial | milliseconds | 🧮 |
| Connector fetch | Remote API latency; HTTP timeout 10 s (OData), RFC 20 s | Source-system dependent | config |
| Hybrid retrieval (Qdrant) | Two prefetch legs × 20, RRF | Tens of ms at the current corpus size | 🧮 |
| Cross-encoder rerank (CPU) | Candidate pool size × model | Full-corpus rerank: 2.0 s/query (benchmark); production pool is far smaller | 📏 `docs/RERANKER_BENCHMARK.md` |
| Rule engine | 28 bounded regexes | Sub-millisecond | 🧮 |
| **LLM (ReAct, ≤ 8 steps)** | Provider speed, tokens, tool calls | ~22 s average per promptfoo case (17 cases in 369.6 s, concurrency 1, local `qwen3.6:35b-a3b`; includes rule-resolved cases, so the LLM path is slower) | 📏 `data/eval/promptfoo_qwen36_results.json` |
| Persistence | One insert, best-effort | ms | 🧮 |

**Capacity hypothesis.** LLM inference is expected to dominate the model path. A measured per-stage percentage requires traces from a representative workload. Every design choice that avoids the call (rule engine, HITL pre-check) is also a performance optimisation. ⚠️ The retired historical material (not validated evidence) target "p95 ≤ 15 s" is not compatible with the measured local-model average, and should become separate targets for the rule path and the LLM path (chapter 14 §14.6).

## 15.2 Concurrency model and current limits

| Limit | Value | Effect |
|---|---|---|
| Graph invocations per process | 4 (semaphore + pool) | Excess → 503 + `Retry-After` |
| API replicas | 2–6 (HPA, CPU 70 %) | 8–24 concurrent diagnoses cluster-wide |
| Worker replicas | 1 (fixed) | ⚠️ Async/event throughput capped by one worker |
| Sync rate limit | 10/min per identity (`/diagnose`, `/a2a`, `/events/incident`) | Async REST and event submissions are subject to their own route limits; the queue decouples acceptance from work |
| Diagnosis timeout | 180 s watchdog (thread not cancelled) | A stuck call still holds a pool slot until it returns ⚠️ |
| Local LLM | One Ollama host; 4 parallel slots on the Ollama server (the value `packages/core/src/app/rag/ingest.py` aligns its `MAX_WORKERS` with; a server-side setting, not read by IIC) | The real ceiling for the local profile |

🧮 **Per-pod throughput, LLM path:** 4 slots ÷ ~22 s ≈ **11 diagnoses/min**, *if* the provider sustains 4 parallel requests at that speed. Rule path: hundreds per minute per pod, bounded by the rate limiter, not CPU.

## 15.3 Bottlenecks, in order

1. **LLM provider throughput** (local GPU host or cloud TPM quota).
2. **Single RQ worker** for async and event traffic.
3. **CPU reranker inside each pod.** It scales with replicas, but each replica pays ~1.5 GiB.
4. **Per-identity rate limit** for sync callers; that is intentional protection, not a defect.
5. Qdrant, Postgres and Redis are not near their limits at the current corpus size and volume.

## 15.4 What happens at 10×, 100×, 1,000×?

Assumed baseline for a mid-size AMS: **1,000 integration incidents/day** (~0.7/min average, peaks at 10× the average). The share answered without an LLM (rules) is unknown until a pilot; the scenarios assume **50 %**. 🧮

| Scale | Volume | What breaks first | What the architecture already gives | What must change |
|---|---|---|---|---|
| **1×** | 1k/day; peaks ~7/min | Nothing | 2 pods (8 slots), single worker, local or cloud LLM | — |
| **10×** | 10k/day; peaks ~70/min, ~35/min needing LLM | Local LLM (≈ 11/min per 4 slots); single worker | HPA to 6 pods; queue absorbs bursts; cloud fallback for **public** data | Worker autoscaling on queue depth (KEDA); 2–3 inference nodes or cloud capacity allowlisted for confidential data; record SLOs |
| **100×** | 100k/day; peaks ~700/min | LLM capacity and cost; reranker CPU; Postgres write/retention | Stateless API; Redis-shared state; real metering | **Alert-storm deduplication** before diagnosis (fingerprint = interface + identifier + error code; diagnose once per cluster, fan out the answer); a dedicated inference tier (vLLM, batching); reranker as a separate service or GPU; `incidents` partitioned by month + retention; semantic cache for repeated fingerprints |
| **1,000×** | 1M/day | Not a diagnosis problem any more: it is noise. No AMS needs a million diagnoses; it needs a few thousand distinct problems found inside a million events | Event-driven entry (AEM/AMQP) and idempotency already in place | Correlation tier upstream (stream processing over the broker); topic partitioning per tenant/system; multi-region inference; per-tenant quotas and isolation; GraphRAG as the incident-cluster memory |

**Illustrative volume at 100×**: 50k LLM diagnoses/day × ~3k tokens ≈ 150M tokens/day (~4.5B/month). This volume alone does not establish an economic preference for self-hosting; compare measured total costs before choosing an inference tier.

## 15.5 Scaling levers available today

| Lever | Type | Status |
|---|---|---|
| HPA on API pods | Horizontal | ✅ |
| Redis-backed circuit breaker, idempotency and A2A tasks | Enables horizontal scale | ✅ |
| Async queue (RQ) | Load levelling | ✅ (worker scaling ⚠️) |
| Rule engine short-circuit | Demand reduction | ✅ |
| HITL pre-check (no LLM on weak evidence) | Demand reduction | ✅ |
| Per-diagnosis budget | Cost containment | ✅ |
| Policy engine scoring (cost/latency preferences) | Route to a cheaper or faster eligible model | ✅ (registry mode) |
| Response or semantic caching | Demand reduction | ❌ Not implemented (only model singletons are cached) |
| Incident deduplication before diagnosis | Demand reduction | ❌ Only event-level idempotency |
| Vertical scaling | Bigger GPU host for local inference | Manual |

## 15.6 Performance test plan (to close the gap)

| Test | Profile | Target environment | Pass criterion |
|---|---|---|---|
| Baseline latency | 100 sequential, 50 % rule / 50 % LLM | k3d + local Ollama | Publish p50/p95 per path |
| Load | 10 concurrent sustained 15 min, async API | k3d, 2→6 pods, worker scaled | No 5xx except 503 with `Retry-After`; queue drains |
| Stress | Ramp until 503 rate > 5 % | k3d | Identify the ceiling and the first bottleneck |
| Soak | 4 h at 50 % of the ceiling | k3d | No memory growth (reranker + torch), stable p95 |
| Spike | 0 → 200 events in 10 s (alert storm) | Event webhook + RQ | Exactly-once diagnoses per event, no loss, backlog drains |

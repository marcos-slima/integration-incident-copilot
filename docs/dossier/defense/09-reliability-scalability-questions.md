# Level 9 — Reliability & Scalability Questions

## Q9.1 — What is your biggest SPOF?

**Short answer.** In the local profile, the single inference host. In Kyma, the single worker replica and the single external Redis. Mitigations exist (policy-respecting cloud fallback, Redis-optional fallbacks), but the real fixes are a second inference node or a managed endpoint, worker autoscaling, and managed Redis with a replica. Organisationally, the biggest SPOF is me; the evidence-based documentation and gates are the bus-factor mitigation.

**Evidence.** ch. 16 §16.4.

---

## Q9.2 — How does the solution recover from failure?

**Short answer.** By class:
- Transient LLM or connector failures: circuit breakers with cooldown, backoff, and failover to eligible providers.
- Crashed pods: restart, with readiness keeping them out of rotation.
- Failed events: released idempotency claim, RQ retries 3×, then the DLQ; AMQP redelivery, then the broker DMQ.
- State: Qdrant's curated tier rebuilds from Git; Postgres needs backups, which don't exist yet.

---

## Q9.3 — What happens when the database is unavailable?

**Short answer.** The diagnosis still returns. Persistence is best-effort, so that incident is just not recorded. Admin and registry features are unavailable. If the managed registry (`LLM_REGISTRY_DB`) is the source of model configuration, the policy fails closed rather than guessing.

---

## Q9.4 — What happens when the AI service is unavailable?

**Short answer.** The circuit opens after 3 transport failures in 30 s, then backoff and the next eligible provider. If none is eligible for that data's sensitivity, there's an explicit error. Rule-engine answers are unaffected. Non-retryable classes (context limit, budget exhausted, validation) stop immediately instead of burning retries.

---

## Q9.5 — What happens with 10× the volume?

**Short answer.** At 10k incidents a day, peaks around 70 per minute and about half needing the LLM, the **local inference host saturates first** (about 11 LLM diagnoses per minute per 4 slots at ~22 s each), followed by the single worker. The architecture already provides HPA to 6 pods, queue-based levelling and cloud fallback for public data. To handle it: autoscale workers on queue depth, add inference capacity (a second node or an allowlisted cloud endpoint for confidential data), and set SLOs.

**Evidence.** ch. 15 §15.2–§15.4 (derived, assumptions stated).

---

## Q9.6 — And 100×? 1,000×?

**Short answer.**
- **100×:** the problem becomes LLM capacity and cost (~150M tokens/day). The answer is **dedupe alert storms before diagnosis** (fingerprint = interface + identifier + error code + time window; diagnose once per cluster, fan out the answer), plus a dedicated inference tier (vLLM), the reranker as a service, partitioned `incidents`, and a semantic cache.
- **1,000×:** a million diagnoses a day is noise, not diagnosis. The architecture moves to a correlation tier over the event broker, partitioned per system and tenant, with IIC diagnosing **distinct problems**, not events.

**Self-critique.** These are derived figures. There's no recorded load test yet, and that's the first thing I'd run.

---

## Q9.7 — Your architecture doesn't scale. Prove me wrong.

See **Q11.6** in the red-team questions.

---

## Q9.8 — What are RTO and RPO?

**Short answer.** Not defined yet, and there are no backups, which I state as a gap. Proposal for a pilot: curated knowledge RPO 0 (it's in Git), RTO under 30 minutes via re-ingest; operational records (Postgres) RPO 1 h with PITR, RTO under 4 h; Redis treated as ephemeral.

**Evidence.** ch. 16 §16.5.

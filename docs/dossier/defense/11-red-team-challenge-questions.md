# Level 10 — Architecture Challenge (Pressure Questions)

How to handle pressure: **acknowledge → reframe on criteria → evidence → concede what is fair → state the revisit trigger.** Never get defensive. A fair concession plus a revisit criterion beats winning the argument.

---

## Q11.1 — "I don't agree with your database choice. Convince me."

**Short answer.** "Fair challenge. Which one: Postgres for records, or Qdrant for vectors? For records, the criteria were ACID for the registry and budget ledger, a database-enforced append-only guarantee for contract history, SQL for Grafana, and being optional. Postgres meets all four, and CI proves the migrations and the 45 dashboard queries. For vectors, I needed BM25 and dense fusion in one query because error codes are exact tokens. Qdrant does that natively; pgvector would need a separate lexical strategy."

**Concede.** "If consolidating stores were the priority, pgvector with `tsvector` is a reasonable choice. I'd measure Hit@1 on the same evaluation set before switching."

**Evidence.** ADR-004, ADR-009; CI `migrations_and_dashboards`; CI `rag-quality`.

**Follow-ups.** "Why not HANA Cloud?" → a licence dependency the product is designed to avoid; possible behind the `retrieve()` interface for HANA customers.

---

## Q11.2 — "Why isn't this just a workflow?"

**Short answer.** "Mostly it *is* one, deliberately. The control flow is a fixed, generated, tested state machine. The only non-workflow step is the explanation of incidents no rule covers, which needs language understanding. Remove the LLM and you have a rule engine that answers known errors and says 'unknown' for everything else."

**Rationale.** A workflow that also explains novel incidents with evidence and bounded confidence is the product. A workflow that can't explain them is the status quo.

**Evidence.** ch. 09 §9.1; ADR-001.

---

## Q11.3 — "Why do you need an agent?"

**Short answer.** "I need very little agency, and I limit it to that. Routing isn't agentic (code decides). Connectors aren't tools the LLM calls (code calls them). The only agentic decision is whether to consult an approved web source, bounded to 8 steps. Without an approved source the specialist is a single structured LLM call. 'Agent' here describes the interface (MCP/A2A for other agents) more than autonomy."

**Concede.** "If evaluation showed the web tool adds nothing, I'd remove it and drop ReAct entirely."

**Evidence.** ADR-010, ADR-011.

---

## Q11.4 — "Why not build this without AI?"

**Short answer.** "I did build the without-AI part first: 28 rules, connectors, contract drift, evidence. That handles the known. AI is there for free-text incidents that match no rule, and even then it's boxed in: weak evidence goes to a human before any LLM call, and every answer is bounded by what the pipeline observed. If a customer wanted rules only, `rule_engine` plus HITL works with the LLM disabled."

---

## Q11.5 — "Your architecture is too complex. What would you remove?"

**Short answer.** "Agreed, there's optional surface I'd prune or keep switched off until proven:
1. The ontology enrichment path (DA-61 phases 4–6), currently unwired.
2. The NER validator (DA-80): wire it or delete it.
3. The rollback tables (DA-82), schema without a mechanism.
4. A/B tables until an experiment exists.
5. GraphRAG stays opt-in until verified data exists.

The core I would **not** remove: supervisor, connectors, hybrid RAG, rules, escalation, gateway, guardrails. Each fixes a measured problem."

**Rationale.** Complexity is acceptable when each piece is justified by a recorded defect or requirement. Unwired features are not.

**Evidence.** ch. 18 TD-10…TD-13; audit R5.

---

## Q11.6 — "Your architecture doesn't scale. Prove me wrong."

**Short answer.** "Partly right: today it scales to about 10× with configuration, not beyond without design changes, and I haven't run a load test yet. What's proven: stateless API, Redis-shared state, HPA scaling on k3d, queue levelling for bursts. What breaks first: inference capacity, then the single worker. Beyond 100× the problem is noise, so the answer is incident deduplication before diagnosis, not more GPUs. My next step is a recorded load test on k3d with rule-only and LLM-mix profiles."

**Evidence.** ch. 15; ADR-019; 📏 k3d HPA 1→2.

**Follow-ups.** "Numbers?" → ~11 LLM diagnoses/min per 4 slots at ~22 s (derived from promptfoo timing); rule path bounded by the rate limiter, not CPU.

---

## Q11.7 — "What is the weakest architectural decision?"

**Short answer.** "Two candidates. First, **secrets and key management**: the master key comes from an env var, a runtime-config table has a column that could hold it, and secret-like values were purged from the history on 2026-10-21, with a residual accepted for GitHub-managed PR refs. That's the one I'd fix first. Second, **escalation thresholds** (0.45 / 0.62) are explicit hypotheses, not calibrated values. The design is right, a deterministic signal from observable facts, but the numbers need data."

**Evidence.** ch. 10 S1/S2; TD-07.

---

## Q11.8 — "What would you change today?"

**Short answer.** "Five things:
1. Design around **incident fingerprints and deduplication** from day one.
2. Make the **evidence-sufficiency gate** the first design decision, not a later one.
3. Split `nodes.py` and enforce layers with an import contract and a type checker from week one.
4. Async LLM calls with real cancellation.
5. External KMS and OpenTelemetry from the start.

What I'd keep: deterministic-first, evidence over self-assessment, sovereignty by real origin, the single gateway, tested documentation."

**Evidence.** ch. 18 §18.3.

---

## Q11.9 — "What happens if the number of incidents increases 1,000×?"

**Short answer.** "At 1,000× you aren't diagnosing incidents, you're drowning in events. The architecture moves upstream: a correlation tier over the event broker groups events by fingerprint and time window, and IIC diagnoses each **distinct** problem once and fans out the answer. Partitioned topics per system/tenant, a dedicated inference tier, and per-tenant quotas. The current event contract (CloudEvents, idempotency, AMQP) is the right entry point for that; the correlation tier is the missing piece."

---

## Q11.10 — "What happens if the LLM starts hallucinating?" (e.g. after a model update)

**Short answer.** "Three lines of defence:
1. **At change time:** a model or prompt change triggers promptfoo on the real pipeline, including hallucination traps (unknown identifiers, wrong-cause cases), and the digest gate blocks untested prompt changes.
2. **At runtime:** an invented source is discarded and confidence capped, weak evidence goes to a human, and confidence follows evidence rather than the model.
3. **After the fact:** the verification loop records `diagnosis_correct`; a falling verified-accuracy rate or rising abstention rate is the alert signal. I'd roll back the model by configuration, since it's a registry or ConfigMap value."

**Self-critique.** The online alert on accuracy drift doesn't exist yet; the data for it does.

---

## Q11.11 — "How do you prove the Copilot is actually providing value?"

**Short answer.** "Today I can prove the **mechanisms** (tests, evaluations, k3d run), not the business value, because there's no production pilot. The value proof is designed in: every incident records latency, deflection, escalation, cost and, after verification, correctness. A pilot would baseline MTTR and escalation rate for 4–6 weeks without IIC, then measure the same incident classes with it. Success criteria: verified accuracy ≥ 80 %, grounded rate ≥ 70 %, MTTR reduction on recurring classes, cost per incident within budget."

**Evidence.** ch. 02 §2.6; ch. 14 §14.6.

---

## Q11.12 — "Isn't 17 test cases too few to choose a model?"

**Short answer.** "Yes, for a statistical claim. It's a regression suite of the cases that matter most, including guardrail traps, and its decision rule is about reproducible failure on critical cases, not averages. For retrieval I apply statistics (McNemar on 90 queries), and it showed the benchmark has saturated. The next step is a larger, harder evaluation set, ideally built from verified pilot incidents."

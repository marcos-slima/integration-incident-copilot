# Level 2 — Solution Architecture Questions

## Q2.1 — Explain the architecture.

**Short answer.** It's a modular monolith with a deterministic agentic pipeline. Five channels feed one LangGraph state machine: supervisor → connector → retrieval → specialist → report. The specialist runs the rule engine, then an evidence check, then (only if justified) a bounded ReAct LLM call through a single AI Gateway, then guardrails. Everything around the LLM is code. Optional services (Postgres, Redis, Neo4j, Langfuse) add capabilities without being required to run.

**Deep answer.**
- **Edge:** REST, events, MCP, A2A, admin; a credential per surface; rate limits; bulkhead of 4 per pod.
- **Orchestration:** `run_diagnosis` with admission control and a 180 s watchdog; the graph shape is decided once at build time (GraphRAG on/off).
- **Knowledge:** Qdrant hybrid (dense + BM25, RRF), cross-encoder rerank, calibrated admission, reference fallback.
- **Reasoning:** 28 rules; escalation pre-check; personas; versioned prompt; structured output.
- **AI control plane:** sensitivity × real origin policy, budget per diagnosis, circuit breakers, typed failover, real metering.
- **Trust layer:** evidence list with trust levels, two confidences, escalation reason, XAI explanation, AI warning.
- **Persistence:** incident provenance (optional Postgres), Fernet-encrypted evidence.

**Rationale.** The LLM is the least reliable component, so it is boxed in: one call site, one gateway, checks before and after.

**Trade-offs.** One deployable unit means no independent scaling per stage, but the stages share state and are sequential anyway.

**Evidence.** ch. 04 (generated graph), ADR-001, `packages/core/src/app/agent/graph.py::build_graph`.

**Follow-ups.** "Why a monolith?" (Q2.2) · "Why LangGraph?" (Q3.2)

---

## Q2.2 — Why did you choose this architecture?

**Short answer.** Because the requirements were auditability, reproducibility, low cost for known errors, deployability without SAP AI Core, and operability by one person. A deterministic state machine in one deployable meets all five. Microservices would have added distributed failure modes with no scaling benefit, and an autonomous agent would have made behaviour and cost unpredictable.

**Rationale.** The decisions that must be identical on replay (routing, rules, evidence, escalation, data policy) are code. The one thing rules cannot do, explaining novel incidents, is delegated to the LLM under constraints.

**Evidence.** ADR-001 (criteria table); ch. 05 §5.1.

**Follow-ups.** "When would you split it?" → when one stage needs its own scaling or runtime, e.g. reranker on GPU or a shared inference tier (ADR-001 revisit criteria).

---

## Q2.3 — What alternatives did you evaluate?

**Short answer.** Five families. (1) Microservices per stage. (2) An autonomous LLM agent planning its own tools. (3) Rules or workflow only. (4) SaaS AIOps or a fully SAP AI Core-native build. (5) The chosen hybrid: deterministic pipeline with a bounded LLM. Within the design, many component alternatives are recorded in the decision log, including models compared with promptfoo, `aiormq` replaced by qpid-proton, label-based vs origin-based sovereignty, and threshold before vs after the reranker.

**Why not AI Core-native.** It requires BTP plus HANA Cloud, which excludes the ECC-on-premise and no-budget segment the product exists for. It remains reachable: Generative AI Hub could become another origin behind the gateway.

**Evidence.** ADR-001 alternatives; ADR-007; ADR-005; ADR-013; ADR-008.

**Follow-ups.** "Which alternative was closest?" → pgvector instead of Qdrant (ADR-009); I'd reconsider it if consolidating stores became the priority.

---

## Q2.4 — What are the major architectural trade-offs?

**Short answer.** Five:
1. **Determinism over autonomy:** predictable and auditable, less flexible on novel investigations.
2. **Top-1 context over recall:** verifiable citations, but no multi-document reasoning.
3. **Fail-closed sovereignty over availability:** some requests fail rather than leak.
4. **Optional infrastructure over guarantees:** "clone and run", but weaker guarantees without Redis/Postgres.
5. **Recommend over act:** no operational risk, but no automated remediation.

**Evidence.** ADR-001, ADR-008, ADR-013, ADR-019, ADR-011 (trade-off tables).

**Follow-ups.** "Which trade-off would you revisit first?" → top-1 context, once the corpus is large enough to measure multi-chunk benefit (TD-09).

---

## Q2.5 — Draw the deployment.

**Short answer.** One image, two roles (API and RQ worker). On Kyma: APIRule → Service → API pods (HPA 2–6), one worker, ConfigMap and Secret, with Qdrant and Redis provisioned separately and the LLM external (OpenAI primary, Azure OpenAI allowlisted for confidential data). Locally it's Compose profiles; on k3d, the same Kyma base with an overlay that adds Qdrant and Redis.

**Trade-offs.** The Kyma profile currently has no Postgres, so there's no audit trail there; that's the first thing to add for a pilot.

**Evidence.** ch. 04 §4.6; `deploy/kyma/`; `deploy/local/`.

---

## Q2.6 — What is the most important architecture principle in IIC?

**Short answer.** *Evidence over self-assessment.* The LLM's confidence is never trusted on its own. Confidence is capped by what the pipeline observed, a cited source must have been retrieved, and escalation is decided from observable facts. Everything else follows from that.

**Evidence.** invariant 4; `packages/core/src/app/agent/nodes.py::_assemble_evidence`; `packages/core/src/app/agent/escalation.py::compute_escalation_signal`.

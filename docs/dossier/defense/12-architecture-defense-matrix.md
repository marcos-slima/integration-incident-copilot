# Architecture Defense Matrix

The one-page revision sheet: each row is a decision you must be able to defend in under a minute.

| Decision | Why | Alternative | Trade-off | Risk | Evidence | Interview question |
|---|---|---|---|---|---|---|
| Modular monolith, deterministic LangGraph pipeline | Auditability, reproducibility, one maintainer | Microservices; autonomous agent | No per-stage scaling; less autonomy | Large modules (TD-01) | ADR-001; `packages/core/src/app/agent/graph.py::build_graph` | Q2.1, Q2.2, Q11.2 |
| LLM only after rules and evidence check | Cost, trust, latency | LLM for everything | Some cases go to humans | Uncalibrated thresholds | ADR-010; UC-01; `tests/test_hitl.py` | Q1.4, Q11.4 |
| Supervisor routes in code | Reproducible, free | LLM router | Keyword/interface-type limits | Persona value unmeasured | DA-22; `packages/core/src/app/agent/supervisor.py::classify_domain` | Q5.10, Q11.3 |
| Evidence over self-assessment | LLM confidence unreliable | Trust model's confidence | Correct answers sometimes capped | Heuristic caps | invariant 4; `tests/test_evidence.py` | Q2.6, Q5.4 |
| Cited-source verification | Detect invented sources | Prompt instruction | Needs top-1 attribution | In-document errors still possible | `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada` | Q5.4 |
| Hybrid RAG + cross-encoder, post-rerank admission | Exact codes + paraphrases; fix of a real defect | Dense only; threshold before rerank | ~1.5 GiB per pod | Saturated benchmark | ADR-008; DA-25/42 | Q5.2, Q6.3 |
| Top-1 context | Avoid blending; verifiable citation | Top-k context | No multi-document reasoning | Misses multi-cause incidents | DA-1 | Q2.4 |
| RAG, not fine-tuning | Freshness, citations, no dataset | Fine-tuning | Prompt size / retrieval dependency | Corpus coverage | ch. 09 §9.5 | Q5.3 |
| Local-first open-weight model, real-pipeline selection | Sovereignty, cost, vendor independence | Cloud frontier only; AI Core only | Lower raw capability | Kyma model not evaluated | ADR-007; promptfoo 17/17 | Q5.1, Q11.12 |
| Sovereignty by real origin, fail-closed | Labels can lie; unknown mode used to fail open | Label-based routing | Requests fail instead of degrade | Regex-only redaction in `cloud_with_dlp` | ADR-013; DA-43; `GET /llm/policy` | Q7.1 |
| Single AI Gateway + policy engine | One choke point for governance | Calls from nodes | One more abstraction | — | invariant 3; `packages/core/src/app/llm/routing.py::evaluate_routing` | Q3.3 |
| Read-only tools, fail-closed registry | Injection cannot become action | Rich toolset | No remediation | — | ADR-011; `packages/core/src/app/mcp/policy.py::enforce` | Q5.7, Q7.4 |
| Credential per surface + session for humans | Blast radius; usability | One shared key | Several secrets | No roles / IdP | ADR-014; DA-54 | Q7.2 |
| CloudEvents + AMQP 1.0 + RQ + idempotency | Native SAP brokers; at-least-once | Webhook only; aiormq; Kafka | Proton sync in async app | No real broker run | ADR-005; DA-40 | Q4.3, Q4.5 |
| Five surfaces, one pipeline | Reach into agent ecosystems | REST only | More surfaces to secure | Protocol churn | ADR-006 | Q1.6 |
| Optional Postgres, best-effort writes | Clone and run; availability | Mandatory DB | No audit in DB-less profiles | Unbounded growth | ADR-004 | Q6.1, Q9.3 |
| Qdrant | Native sparse + dense | pgvector | Extra service | Single instance | ADR-009 | Q6.2, Q11.1 |
| Stateless pods + Redis shared state + bulkhead | Correctness across replicas; predictable latency | Sticky sessions; unbounded concurrency | Redis required for >1 replica | No load test | ADR-019 | Q9.5, Q11.6 |
| Fail-soft availability, typed failures | Outages degrade, bugs surface | Catch-all fallback | Explicit errors | No chaos tests | ADR-020; DA-68 | Q5.8, Q9.4 |
| One image, Kustomize, k3d validation | Parity, reproducibility | Helm; per-env copies | Kyma unproven | APIRule deprecation | ADR-017; `docs/EVIDENCIA_K3D_2026-10-18.md` | Q2.5, Q8.2 |
| Quality gates as tests | Claims become invariants | Manual review | Gate maintenance | Hermeticity issues | ADR-016; 24 gates | Q8.1, Q8.3 |
| Real graph + substituted edges | Catch integration bugs deterministically | Mock every node | LLM quality evaluated separately | No load/chaos tests | ADR-018 | Q8.1 |
| Avoid → budget → meter → route within policy | Cost bounded and measured | Per-call cap only | Registry pricing upkeep | Flat default price | ADR-021 | Q10.1, Q10.2 |
| Three-plane observability | AI-aware, sovereign | Generic APM | Three tools | No alerts, no OTel | ADR-015 | Q4.4 |

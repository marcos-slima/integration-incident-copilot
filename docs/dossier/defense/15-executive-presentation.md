# Executive Presentation — 10–15 Minute Talk Track

Twelve slides, about one minute each, plus three minutes for questions. Each slide lists the **message** (one sentence to land), the **content** and the **speaker notes**. Diagrams reuse the dossier's Mermaid views.

---

## 1. Problem (1 min)

**Message:** Integration incidents are the most expensive support tickets because nobody owns the space between systems.

**Content:**
- One failure, three owners: sender, middleware, receiver.
- Evidence scattered: message monitor, ITSM ticket, logs, wiki, a senior's memory.
- The same errors re-diagnosed: expired credentials, IDoc 51, pool exhaustion, contract changes.

**Notes:** Open with a concrete case. "A Salesforce order doesn't reach S/4. ServiceNow ticket, CPI log, OData timeout. Who looks first, and where?"

## 2. Opportunity (1 min)

**Message:** AI can shorten diagnosis, but only if it's trustworthy, governed and affordable for landscapes outside SAP AI Core.

**Content:** SAP-native AI assumes BTP + AI Core + HANA Cloud. Generic chatbots have no system facts and no data controls.

## 3. Solution (1 min)

**Message:** IIC returns root cause, next steps and the evidence behind them, with how much to trust each source.

**Content:** Five channels in (UI, REST, events, MCP, A2A) → facts + knowledge + rules + bounded AI → answer with sources, trust levels and two confidences.

**Notes:** Show the IDoc 51 screenshot from the README: answered by a rule, zero LLM calls.

## 4. Architecture (1.5 min)

**Message:** A deterministic pipeline with the AI boxed into one step.

**Content:** Diagram from ch. 01: supervisor → connector → hybrid RAG → rules → (evidence check) → LLM via gateway → guardrails → report. One image, Kyma-ready.

**Notes:** "Everything that must be identical on replay is code. The LLM writes the explanation."

## 5. AI Architecture (1.5 min)

**Message:** Evidence over self-assessment.

**Content:**
- Rules first (28).
- Weak evidence → human **before** any LLM call.
- Hybrid RAG + multilingual reranker; top-1 context.
- Confidence capped by evidence; invented sources discarded.
- Model chosen on the real pipeline (17/17); a reproducible failure on a critical case disqualifies a model.

**Notes:** Tell the qwen3.6 story in two sentences: rejected once, adopted after the pipeline evolved. Same method both times.

## 6. Integration Architecture (1 min)

**Message:** Multi-vendor by design, SAP-native where it matters.

**Content:** 10 connectors (CPI, RFC, PO, CAP, SFSF, APIM, Ariba, ServiceNow, Salesforce, Workday); CloudEvents + AMQP 1.0 for SAP Event Mesh; idempotent consumers; OData contract drift detection; A2A + MCP for Joule-class agents.

## 7. Security (1 min)

**Message:** Confidential by default; data goes only where policy allows, decided on the real endpoint.

**Content:** Sovereignty by real origin, fail-closed; PII redaction before prompts and traces; encryption at rest; read-only tools; credential per surface.

**Notes:** Show `GET /llm/policy` as "the policy is auditable through an API".

## 8. DevOps (1 min)

**Message:** Quality is enforced by machines.

**Content:** About 1.94k tests, 84 % coverage; 24 quality gates that turn documentation and measurement claims into build failures; real Qdrant, Neo4j and Postgres in CI; Kubernetes bundle validated on k3d.

## 9. Business Value (1 min)

**Message:** Faster diagnosis of recurring errors, governed AI adoption, retained knowledge, measurable from day one.

**Content:** KPIs already instrumented: latency, deflection, grounded rate, verified accuracy, cost per incident. Pilot plan: 4–6-week baseline, then compare.

**Notes:** Be explicit: "Mechanisms are proven; business value needs a pilot. Here's how we'd measure it."

## 10. Architecture Decisions (1 min)

**Message:** Every major choice is a recorded, revisitable decision.

**Content:** ~90 DAs → 21 ADRs; three examples:
- Threshold moved after the reranker.
- Sovereignty switched from provider label to real origin.
- Human review moved before the LLM call.

## 11. Limitations (1 min)

**Message:** Here is what is not proven yet, and the plan.

**Content:** Not on Kyma yet; production model not evaluated; no backups or alerts; 6 of 10 connectors not tenant-validated; secrets history purged 2026-10-21 (residual PR refs accepted); no load test.

**Notes:** Saying this yourself is the credibility moment of the talk.

## 12. Future Evolution (1 min)

**Message:** From diagnostic copilot to integration-operations agent platform, governed at every step.

**Content:** Near: Kyma, evaluation, ops readiness. Mid: incident deduplication, calibrated escalation, verified-cause memory, Cloud ALM source, Joule/Agent Hub registration. Target: governed remediation with approvals, predictive signals.

---

## Closing line

> "IIC doesn't ask you to trust AI. It shows you the evidence, tells you how much to trust it, and asks a human when the evidence isn't enough."

## Likely questions in the Q&A slot

Q1.3 (value) · Q2.2 (why this architecture) · Q5.4 (hallucination) · Q7.1 (data protection) · Q11.6 (scale) · Q11.8 (what you'd change).

# Level 1 — Executive Questions

## Q1.1 — What is IIC?

**Short answer.** IIC, the Integration Incident Copilot, diagnoses enterprise integration incidents across SAP and non-SAP systems. It reads the incident, pulls facts from the source system, searches a curated knowledge base, and returns the probable root cause, concrete next steps and the evidence behind them, each source tagged with how far it can be trusted. Known errors are answered by deterministic rules, with no AI cost. The LLM handles only what rules cannot.

**Deep answer.**
- Inputs arrive through five channels: web UI, REST, CloudEvents webhooks, AMQP 1.0 from SAP Event Mesh/Solace, and other AI agents via MCP and A2A.
- Ten connectors (CPI, ECC/S4 via RFC, PO/PI, CAP, SuccessFactors, APIM, Ariba, ServiceNow, Salesforce, Workday) provide facts.
- Hybrid search (dense + BM25) with a multilingual reranker retrieves the best playbook.
- A rule engine answers known errors. If none matches and the evidence is strong enough, an LLM explains; if the evidence is weak, a human reviews **before** any paid inference.
- Every answer carries its sources, trust levels and two confidences, plus model and prompt provenance.

**Rationale.** In integration operations, *why* matters as much as *what*. An unexplained AI answer is not actionable, so evidence is part of the product.

**Trade-offs.** It recommends; it does not act. Remediation is deliberately out of scope until governed write tools exist.

**Alternatives / why not.** A chatbot over documentation has no system facts and no trust model. Monitoring tools (Cloud ALM, CPI monitor) detect *that* something failed, not *why* or *what to do*.

**Evidence.** `README.md`; ch. 01; UC-01…UC-09 in `docs/CASOS_DE_USO.md` backed by `tests/test_casos_de_uso.py`.

**Follow-ups.** "Who uses it?" · "How is it different from Joule?" · "Is it in production?"

---

## Q1.2 — What problem does it solve?

**Short answer.** Integration incidents cross ownership boundaries, so nobody owns the diagnosis. Analysts jump between message monitors, tickets, logs and tribal knowledge, and the same errors keep being re-diagnosed. IIC puts the facts and the known fix in front of the analyst in one answer, and says how much to trust it.

**Deep answer.** Four pains:
1. Facts scattered across systems → connectors fetch them automatically.
2. Recurring errors re-diagnosed → rule engine and curated playbooks.
3. AI answers that cannot be trusted → evidence, confidence caps, human review on weak evidence.
4. Production data that must not leave the company → sovereignty policy by real origin, local inference.

**Trade-offs.** Value depends on the quality of the curated knowledge. A thin corpus means more escalations to humans.

**Evidence.** ch. 03 §3.1; ADR-013.

**Follow-ups.** "How do you measure that it works?" (Q1.3, Q11.11)

---

## Q1.3 — What business value does it generate?

**Short answer.** Shorter time to diagnosis for recurring integration errors, fewer escalations to seniors, retained knowledge, and AI adoption without a mandatory SAP AI Core budget. I'm careful here: the mechanisms are built and tested, but there is no production pilot yet, so MTTR reduction has **not been measured**.

**Deep answer.**
- **Measurable by design:** the system already records latency, rule-engine deflection, escalation rate, verified accuracy (`diagnosis_correct`) and real cost per diagnosis.
- **Pilot plan:** baseline MTTR and escalation rate for 4–6 weeks without IIC, then compare on the same incident classes.
- **Economic angle:** for landscapes without BTP, the alternative (AI Core + mandatory HANA Cloud) is in the €130k–€270k year-1 range per a third-party aggregator. IIC runs on local hardware or the customer's existing OpenAI/Azure contract.

**Trade-offs.** Without a pilot, value claims are hypotheses. I state that openly.

**Evidence.** ch. 02 §2.6 (KPIs and data sources); retired historical material (not validated evidence) (order of magnitude, single source).

**Follow-ups.** "What KPI would you commit to?" → verified accuracy ≥ 80 % and grounded rate ≥ 70 % as pilot targets (ch. 14 §14.6).

---

## Q1.4 — Why does this solution need AI?

**Short answer.** It needs AI for the long tail, not for everything. Known errors are answered by code. AI is needed when the incident is free text with logs, the pattern is not in the rules, and someone has to connect symptoms, system facts and playbooks into an explanation. That's language understanding, which rules cannot enumerate.

**Deep answer.** The design is "deterministic first, probabilistic last". Routing, rule matching, evidence, confidence caps, escalation and data policy are all code. The LLM writes the explanation and may decide to consult an approved web source. Even then, its output is checked: a cited source must have been retrieved, and confidence is capped by evidence.

**Alternatives / why not.** Rules only: covers only what is already known. AI everywhere: unpredictable cost and behaviour, hard to audit.

**Evidence.** ch. 09 §9.1 (deterministic vs probabilistic map); ADR-001.

**Follow-ups.** "Why not just a workflow?" (Q11.2) · "What if the AI is wrong?" (Q5.6)

---

## Q1.5 — Is it in production? Who uses it?

**Short answer.** No, and I'm precise about what is proven. It runs end to end locally and in CI. The Kubernetes bundle was validated on k3d with rollout, probes, auth, rule and LLM diagnoses, and HPA scaling. Four connectors were validated against real tenants. Deployment on SAP BTP Kyma is ready but not applied, because Kyma access was never granted. There are no users in production yet.

**Evidence.** `docs/EVIDENCIA_K3D_2026-10-18.md`; ch. 01 "Current state"; ch. 11.

**Follow-ups.** "What's missing for a pilot?" → roadmap near-term list (ch. 20 §20.2): Kyma with Postgres, cloud model evaluation, alerts, backups, findings S1/S2.

---

## Q1.6 — How does it relate to SAP Joule and SAP's AI strategy?

**Short answer.** It's complementary. Joule is SAP's general copilot and orchestrator; IIC is a specialist for integration incidents. It already exposes A2A and MCP, the protocols agent ecosystems use, so a Joule-class orchestrator can delegate integration diagnosis to it. It also runs where SAP AI isn't available, such as ECC on-premise.

**Deep answer.** Cloud ALM detects; IIC explains and recommends. Generative AI Hub could be one more LLM origin under the same sovereignty policy. Kyma is the target runtime. Registration in SAP's agent catalogue is a planned step (DA-31).

**Evidence.** ch. 07 §7.4; ADR-006; `packages/core/src/app/a2a/agent_card.py`.

**Follow-ups.** "Why not build it on AI Core?" (Q2.3)

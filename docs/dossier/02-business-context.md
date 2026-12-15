# 02 — Business Context

## 2.1 Business setting

Large SAP customers run **hybrid integration landscapes**: SAP Integration Suite (CPI), SAP PO/PI on-premise, IDoc/RFC into ECC or S/4HANA, CAP extensions on BTP, SuccessFactors replication, and SaaS endpoints such as Salesforce, ServiceNow, Workday and Ariba. Integration incidents are the costliest kind of support work for three reasons:

- **They cross ownership boundaries.** The sender, the middleware and the receiver often belong to three teams or vendors.
- **The evidence is scattered.** Message monitors, ITSM tickets, application logs, OData `$metadata`, and runbooks kept in wikis or people's heads.
- **The same error keeps coming back.** Expired credentials, certificate rotations, IDoc status 51, gateway pool exhaustion and contract changes recur, yet each occurrence is re-diagnosed from scratch.

IIC is **multi-vendor by design**: SAP is one connector family among equals, not the architectural axis (DA-22 and DA-59; principle recorded in `docs/DECISOES_DE_ARQUITETURA.md`).

## 2.2 Stakeholders

| Stakeholder | Interest | What IIC gives them |
|---|---|---|
| Head of AMS / Integration CoE | MTTR, backlog, cost per ticket, knowledge retention | Faster triage, reusable knowledge base, a measurable verification loop |
| L1/L2 integration analysts | Know what to check first and why | Root cause, next steps and sources with trust levels |
| L3 / integration architects | Fewer escalations for known errors; early warning of contract changes | Rule engine for known errors, OData drift detection (DA-52) |
| ITSM / monitoring owners | Automation without opaque AI | Event ingestion (CloudEvents, AMQP 1.0), deterministic escalation signal |
| CISO / Data Protection Officer | No uncontrolled egress of production data to cloud LLMs | Sovereignty policy by real origin (DA-43), PII redaction (DA-30), encryption at rest (DA-47, DA-60) |
| CIO / CTO | AI adoption without lock-in or a mandatory BTP AI budget | Local or customer-owned LLM, provider-agnostic gateway, TCO analysis |
| Platform / DevOps | Operable, observable, deployable | Docker Compose, Kyma/K8s manifests, health/readiness probes, Prometheus/Grafana/Langfuse |

## 2.3 Personas (derived from the implemented surfaces)

| Persona | Goal | Main surface | Authentication |
|---|---|---|---|
| **Ana, L2 integration analyst** | Diagnose a failed message in minutes and know whether to escalate | Web UI → `POST /diagnose` | Session cookie (DA-54) or `X-API-Key` |
| **ITSM automation** | Get a diagnosis when an incident is created, before a human picks it up | `POST /events/incident` (CloudEvents), AMQP 1.0 consumer | `X-Event-Mesh-Api-Key` (dedicated key, DA-18) |
| **Partner AI agent** (Joule-class or custom) | Use IIC as a specialised diagnostic skill | MCP `/mcp`, A2A `/a2a`, agent card `/.well-known/agent-card.json` | Dedicated A2A key; MCP behind the capability registry (DA-27) |
| **Reviewer / L3 expert** | Approve, edit or reject low-evidence diagnoses; confirm the real root cause | `POST /incidents/{id}/review` (DA-75), `POST /incidents/{id}/verify` (DA-28) | Session or API key |
| **Platform admin** | Manage models, credentials, systems, users and budgets without editing `.env` | `/admin` UI and `/admin/api/*` | `ADMIN_API_KEY` |

> Personas are derived from the surfaces and auth model that exist in the code. They have **not** been validated with real users. ⚠️ Gap

## 2.4 Business objectives

| ID | Objective | How the architecture serves it |
|---|---|---|
| BO-1 | Reduce time-to-diagnosis for integration incidents | Rule engine short-circuit, connector facts fetched automatically, top evidence in the prompt |
| BO-2 | Make AI-assisted diagnosis trustworthy enough to act on | Evidence/Trust layer, confidence caps, `diagnosis_confidence` computed by the pipeline rather than the model |
| BO-3 | Allow AI adoption where SAP AI Core/BTP is not viable | Local-first inference (Ollama), provider-agnostic gateway, Compose and K8s deployment |
| BO-4 | Protect confidential production data | Confidential by default, egress by real origin only, redaction, encryption |
| BO-5 | Capture and reuse diagnostic knowledge | Curated RAG corpus, human verification loop, GraphRAG history (opt-in), SKOS error taxonomy |
| BO-6 | Integrate into existing operations | Webhook, AMQP 1.0, MCP, A2A; ITSM connector (ServiceNow) |

## 2.5 Business process supported

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    D["Detection<br/>monitor · ITSM · user"] --> I["Intake<br/>UI · event · agent"]
    I --> A["Copilot analysis<br/>facts · RAG · rules · LLM"]
    A --> G{"Evidence<br/>sufficient?"}
    G -->|yes| R["Recommendation<br/>cause · steps · sources"]
    G -->|no| H["Human review<br/>approve · edit · reject"]
    H --> R
    R --> X["Resolution<br/>by the operator"]
    X --> V["Verification<br/>real root cause"]
    V -.->|feeds| K["Knowledge<br/>RAG · graph history"]
    classDef step fill:#eef4fb,stroke:#5b7fa6,color:#1a1a1a
    classDef human fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef know fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class D,I,A,R step
    class G,H,X,V human
    class K know
```

IIC **recommends; humans resolve.** The current version has no tool that writes to a source system. The capability registry is fail-closed, so a write tool would be denied until it is registered with a risk level and an approval requirement (`packages/core/src/app/mcp/policy.py`, `packages/core/data/skills/*.yaml`).

## 2.6 KPIs and how they would be measured

The instrumentation exists, but **no production data exists yet**. The KPIs below are measurable from what the code already persists; their values are pending a pilot. ⚠️ Gap

| KPI | Definition | Data source already in the code |
|---|---|---|
| Diagnosis latency (p50/p95) | Request to response time | `incidents.latency_ms`; Prometheus `iic_diagnosis_latency_seconds` (DA-70); `packages/core/src/app/scripts/load_test.py` (DA-88) |
| Rule-engine deflection rate | Share of incidents answered with no LLM call | `incidents.llm_provider_used = 'rule_engine'` |
| Grounded rate | Share of answers not flagged for escalation | `incidents.should_escalate`, `incidents.escalation_reason` (DA-44) |
| Diagnosis accuracy | Share of verified diagnoses confirmed correct | `incidents.diagnosis_correct`, `verified_root_cause` via `/incidents/{id}/verify` (DA-28/50) |
| Cost per diagnosis | Real token cost per incident | `incidents.cost_usd`, `llm_calls`; `llm_usage`, `llm_cost` tables (DA-48/70) |
| Domain performance | Count, hit@1, latency and cost per domain | `/admin/metrics/domains` (DA-87) |
| Retrieval quality | Hit@1, MRR@5, nDCG@5 on the evaluation set | `data/eval/rag_eval_dataset.json`, CI job `rag-quality`, DA-29 |

Recommended pilot baseline: measure MTTR and the escalation rate for 4–6 weeks **without** IIC, then compare on the same incident classes. Without a baseline, any value claim is anecdotal.

## 2.7 Expected benefits

| Benefit | Mechanism | Confidence today |
|---|---|---|
| Lower MTTR for recurring errors | Rule engine plus curated playbooks | Plausible, mechanism verified (UC-01, UC-04); not measured in production |
| Fewer wrong actions taken on AI output | Confidence capped by evidence, abstention, HITL | Mechanism verified by tests (`tests/test_evidence.py`, DA-75 tests) |
| No data-protection incident from AI usage | Fail-closed sovereignty policy | Policy verified by tests; not certified ⚠️ |
| Lower AI cost | Deterministic path, local model, budget per diagnosis (DA-67) | Mechanism verified; TCO is an analysis, not a measured bill |
| Knowledge retention | Verified root causes stored and re-used | Implemented (DA-28); GraphRAG opt-in, not exercised in production |

# 01 — Executive Summary

> **Review note.** R5 counts are historical. Current application boundaries follow [DA-95 and the ownership matrix](../REPOSITORY_OWNERSHIP.md).

## What IIC is

The **Integration Incident Copilot (IIC)** is an AI diagnostic agent for **enterprise integration incidents**, covering SAP and non-SAP systems. Typical incidents are an IDoc stuck in status 51, an expired OAuth token in a CPI iFlow, a refused RFC connection, or a failed Salesforce→SAP sync raised as a ServiceNow ticket. For each one, IIC:

1. reads the incident, from a person, an ITSM webhook, an event broker or another AI agent;
2. fetches **facts from the source system** through a connector;
3. searches a **curated knowledge base** using hybrid RAG with a reranker;
4. answers known errors with a **deterministic rule engine**, checks whether human review is required when no rule applies, and calls an eligible LLM when the case can proceed;
5. returns the **probable root cause, concrete next steps and the evidence behind them**, each source tagged with a trust level.

## The problem it solves

Integration incidents sit **between** systems, so no single team owns the diagnosis. Each one means correlating a message monitor, an ITSM ticket, logs and tribal knowledge across vendors. The previous commercial comparison was removed because its assumptions were not validated. IIC shows that a governed diagnostic agent can run **locally (Ollama)** or on a provider the customer already contracts, without giving up auditability.

## Who uses it

| User | Surface |
|---|---|
| Integration support analysts (L1/L2 AMS, CoE) | Web UI (React), REST `POST /diagnose` |
| ITSM / monitoring platforms | Webhook `POST /events/incident` (CloudEvents 1.0), AMQP 1.0 (SAP Event Mesh / Solace) |
| Other AI agents | MCP (Streamable HTTP, `/mcp`), A2A 0.3 (JSON-RPC 2.0, `/a2a`) |
| Platform administrators | `/admin` UI and API: model registry, credentials, systems catalogue, users, usage |

## Key capabilities and differentiators

| Differentiator | What it means | Evidence |
|---|---|---|
| **Deterministic first** | 28 rules (22 in code, 6 from a SKOS taxonomy) answer known errors before any LLM call. These answers consume no LLM tokens and are auditable | ✅ `packages/core/src/app/agent/rules.py::KNOWN_ERROR_RULES`, `packages/core/src/app/agent/rules.py::match_known_error`; DA-33, DA-61 |
| **Evidence, not self-assessment** | Each answer lists its sources with a trust level. Confidence is capped by evidence, and a source the LLM cites but never retrieved is discarded | ✅ `packages/core/src/app/agent/nodes.py::_assemble_evidence`, `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails`; DA-15/16/25 |
| **Data sovereignty by real origin** | Free text is confidential by default. Confidential data reaches only local models or explicitly allowlisted cloud origins, judged on the provider's real URL | ✅ `packages/core/src/app/llm/gateway.py::classify_sensitivity`, `packages/core/src/app/config.py` (`sensitivity_default="confidential"`, `data_sovereignty_mode="strict"`); DA-39/43 |
| **Deterministic multi-agent routing** | A supervisor routes to an SAP, SaaS or generic specialist in plain code, with no LLM | ✅ `packages/core/src/app/agent/supervisor.py::classify_domain`; DA-22, DA-63 |
| **Built for other agents** | REST, MCP, A2A and CloudEvents all run the same pipeline | ✅ `packages/core/src/app/main.py`, `packages/core/src/app/mcp/server.py`, `packages/core/src/app/a2a/server.py`, `packages/core/src/app/events/` |
| **Human-in-the-loop on weak evidence** | The pre-inference signal can return a pending decision without an LLM call. Resumable approval, editing and rejection require PostgreSQL checkpointing | ✅ `packages/core/src/app/agent/escalation.py::compute_escalation_signal`, `POST /incidents/{id}/review`; DA-44, DA-75 |
| **Contract drift detection** | The OData observation command can emit an incident for a breaking change. Scheduled operation requires deployment evidence | ✅ `packages/core/src/app/contracts/`; DA-52 |
| **Measured and gated** | RAG quality runs in CI. Quality gates check what the documentation claims, and the diagrams are generated from code or tested against it | ✅ `.github/workflows/`, `packages/core/src/app/evaluation/gates.py`, `tests/test_diagramas.py`; DA-51 |

## Architecture at a glance

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"13px"}}}%%
flowchart LR
    subgraph IN["Channels"]
        direction TB
        UI["Web UI"]
        EV["Events<br/>webhook · AMQP"]
        AG["Agents<br/>MCP · A2A"]
    end
    subgraph CORE["IIC pipeline (LangGraph)"]
        direction LR
        SUP["Supervisor<br/>no LLM"] --> CON["Connector<br/>facts"] --> RET["Hybrid RAG<br/>+ reranker"] --> DIA["Rules → LLM<br/>+ guardrails"] --> REP["Report<br/>+ evidence"]
    end
    subgraph GOV["Governance"]
        direction TB
        GW["AI Gateway<br/>sovereignty · budget"]
        HITL["Human review"]
    end
    subgraph SRC["Systems"]
        direction TB
        SAP["SAP: CPI · RFC · PO<br/>CAP · SFSF · APIM"]
        SAAS["ServiceNow · Salesforce<br/>Workday · Ariba"]
    end
    IN --> SUP
    CON --> SRC
    DIA --> GW
    DIA -.-> HITL
    classDef ch fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef core fill:#eef4fb,stroke:#5b7fa6,color:#1a1a1a
    classDef gov fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef src fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class UI,EV,AG ch
    class SUP,CON,RET,DIA,REP core
    class GW,HITL gov
    class SAP,SAAS src
```

## Main technologies

Python 3.12 · FastAPI · LangGraph/LangChain · Qdrant (dense + BM25, RRF) · cross-encoder reranker `mmarco-mMiniLMv2-L12-H384-v1` · Ollama (`qwen3.6:35b-a3b`) with OpenAI/Azure OpenAI as governed alternatives · PostgreSQL + Alembic · Redis + RQ · Neo4j (opt-in) · rdflib/SKOS · Langfuse · Prometheus/Grafana · React 19 + Vite · Docker Compose · Kubernetes manifests for SAP BTP Kyma.

## Benefits

- **Faster diagnosis of known errors:** rule hits return without any LLM call (UC-04 in `docs/CASOS_DE_USO.md`).
- **Trust through evidence:** an analyst can see *why* a diagnosis was made and how much to trust it.
- **Deployable where SAP AI Core is not an option:** local inference, or the customer's own cloud provider under policy.
- **Agent-ready:** MCP, A2A and CloudEvents support compatible clients. End-to-end Joule registration remains a roadmap item.

## Current state (honest snapshot)

| Dimension | State | Evidence |
|---|---|---|
| Codebase | IIC owns its shell and deployment. The branch consumes the shared Python/UI components from compatibility snapshots in the workspace. | [Ownership matrix](../REPOSITORY_OWNERSHIP.md) · [SDK boundary](../../architecture/boundaries.toml) |
| Tests | 1,943 tests, 84 % coverage (CI floor 80 %) | 📏 audit R5, 2026-10-21, at `90ddb67` |
| Lint / SAST | Ruff clean; bandit 0 High/Medium | 📏 audit R5 |
| Kubernetes | Kyma base applied through the k3d overlay; rollout, `/ready`, auth, rule-engine and LLM diagnoses, HPA 1→2 all confirmed | 📏 `docs/EVIDENCIA_K3D_2026-10-18.md` |
| SAP BTP Kyma | Manifests ready, **not applied** to a real Kyma cluster: trial access was requested and not granted | ⚠️ Gap |
| Real connectors | Validated live: ServiceNow (PDI), Salesforce (Developer Edition), CAP (BTP Trial), RFC logon (ABAP Cloud Developer Trial). The rest run in demo mode | 📄 `docs/en/CONNECTORS.md` |
| Opt-in features | GraphRAG, ontology enrichment, checkpointing/HITL interrupt and web search are **off by default**. DA-64 wires optional `ontology_enrich` before the report; its deployment behavior still needs verification for the target configuration | ⚠️ audit R5 |
| Business KPIs | No production usage yet, so MTTR and deflection are **not measured** | ⚠️ Gap |

## Future direction

Near term: close the R4/R5 audit findings, re-baseline promptfoo for the canonical model (DA-92), and deploy on real Kyma. Medium term: Kyma and Cloud ALM as incident sources (DA-45), SAP AI Agent Hub / Joule registration (DA-31), and GraphRAG with human-verified root causes as an operational memory. Long term: governed remediation with write tools behind the fail-closed capability registry (DA-27) and human approval.

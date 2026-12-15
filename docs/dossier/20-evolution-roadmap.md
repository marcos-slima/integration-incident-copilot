# 20 — Architecture Evolution Roadmap

> **Review note.** Time horizons are planning assumptions. DA-95 product ownership is already defined; migration of IIC workspace dependencies and consumer validation remain pending in this branch. [Ownership and cutover](../REPOSITORY_OWNERSHIP.md).

## 20.1 From current state to target

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    C["<b>Current</b><br/>deterministic-first copilot<br/>10 connectors · 5 channels<br/>HITL · sovereignty<br/>k3d-validated"]
    N["<b>Near term · 0–3 mo</b><br/>close audit findings<br/>Kyma go-live + Postgres<br/>cloud model eval<br/>alerts · OTel · backups"]
    M["<b>Mid term · 3–9 mo</b><br/>incident dedup + cache<br/>calibrated escalation<br/>verified-cause memory<br/>Joule / Agent Hub · CALM source"]
    T["<b>Target · 9–18 mo</b><br/>integration-ops agent platform<br/>governed remediation<br/>predictive signals<br/>multi-tenant SaaS / BTP"]
    C --> N --> M --> T
    classDef c fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef n fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef m fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef t fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class C c
    class N n
    class M m
    class T t
```

## 20.2 Near term (0–3 months): production readiness

| Item | Why | Depends on |
|---|---|---|
| Close high-severity findings: residual PR-ref purge and credential rotation, master-key column, CVEs, ontology node placement | Credibility and security | — |
| Kyma deployment with managed Postgres, Redis and Qdrant; APIRule v2 + JWT (IAS/XSUAA) | Production platform | Kyma access |
| promptfoo evaluation of the cloud model used in Kyma | Production quality evidence | Credentials |
| Alert rules, JSON logs with correlation id, OTel context | Operability | — |
| Backups + retention on `incidents` | Data safety and cost | Postgres |
| Image push + SBOM + signing; automated k3d run in CI | Delivery | — |
| Recorded load test (rule vs LLM path) | Capacity planning | k3d |

## 20.3 Mid term (3–9 months): value at scale

| Item | Why |
|---|---|
| **Incident fingerprint + deduplication + semantic cache** | The biggest cost and scale lever (chapter 15) |
| **Calibrated escalation** using verified incidents | Better HITL precision; fewer wasted reviews |
| **Verified-cause memory**: verified root causes written back into the curated corpus with review | Turns operations into knowledge (closes the loop) |
| GraphRAG on by default once verified data exists | History-aware diagnosis |
| **SAP Cloud ALM and Kyma as incident sources** (DA-45) | Detection → diagnosis without human hand-off |
| **Joule / SAP AI Agent Hub registration** (DA-31) via A2A/MCP | IIC as a specialist skill in SAP's agent ecosystem |
| Role-based UI (analyst / reviewer / admin) with OIDC | Enterprise adoption |
| Real-tenant validation for every connector | Trustworthy facts |

## 20.4 Target architecture (9–18 months)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    SRC["<b>Signals</b><br/>CALM · CPI monitor<br/>AEM events · ITSM"]
    COR["<b>Correlation</b><br/>fingerprint · dedup<br/>clusters · predictive"]
    DIAG["<b>Diagnosis (today's IIC)</b><br/>rules → evidence → LLM<br/>HITL · sovereignty"]
    MEM[("<b>Operational memory</b><br/>verified causes<br/>graph + corpus")]
    REM["<b>Governed remediation</b><br/>write tools in registry<br/>approval · audit · rollback"]
    AG["<b>Agent ecosystem</b><br/>Joule · ITSM copilots<br/>A2A · MCP"]
    SRC --> COR --> DIAG --> REM
    DIAG <--> MEM
    AG <--> DIAG
    classDef a fill:#f4f4f4,stroke:#8a8a8a,color:#1a1a1a
    classDef b fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef c fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef d fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class SRC,AG a
    class COR,DIAG b
    class MEM c
    class REM d
```

## 20.5 Evaluation of candidate evolutions

| Evolution | Value | Risk | Prerequisites already in place | Verdict |
|---|---|---|---|---|
| **Autonomous incident remediation** | High (MTTR) | High (operational damage, injection becomes action) | Fail-closed capability registry with `destructive`/`approval_required` (DA-27/63), HITL interrupt (DA-75), audit trail | **Governed, not autonomous**: start with low-risk reversible actions (restart iFlow, re-process IDoc) behind human approval; autonomy only per action class with a measured success rate |
| **Predictive incident detection** | Medium–high | Medium (false alarms) | Contract drift (DA-52) is already a predictive signal; usage and circuit metrics | Extend from contract drift to certificate/credential expiry and error-rate trends first; ML forecasting later |
| **Multi-agent architecture** (beyond supervisor + 3) | Medium | Medium (cost, non-determinism) | Supervisor, YAML skills, A2A | Add specialists only where personas measurably beat the generic one (DA-22 limitation 3 still unmeasured) |
| **Advanced RAG** (query rewriting, multi-hop, parent-child chunks) | Medium | Low–medium | Hybrid + reranker + calibrated admission | Only after a harder evaluation corpus exists (TD-09) |
| **Knowledge graph** (topology System→API→iFlow→Credential) | High for root-cause *propagation* | Medium (data acquisition) | Neo4j model, SKOS taxonomy, `integration_systems` catalogue | Feed topology from real sources (CPI/APIM metadata, CALM), never invented (DA-28 principle) |
| **Event-driven architecture** (end to end) | High at scale | Low | CloudEvents, AMQP 1.0, idempotency, RQ | Natural next step with correlation |
| **ITSM integration** (write-back) | High | Low–medium | ServiceNow connector (read) | Post diagnosis as work note; status sync |
| **Observability integration** (CALM, Cloud Logging, OTel) | High | Low | `/metrics`, Langfuse | OTel first |
| **SAP Joule integration** | High (SAP ecosystem reach) | Dependent on SAP program access | A2A 0.3 agent card, MCP server | Register via SAP's agent catalogue when available (DA-31) |
| **Autonomous workflows** | Medium | High | LangGraph + checkpointing | Only as approved runbooks with human gates |
| **Additional integration platforms** (MuleSoft, Boomi, Azure Integration Services, AWS EventBridge) | Medium | Low | 9-surface connector checklist + coverage map (DA-58/59) | Driven by customer demand |

## 20.6 Positioning on the SAP AI architecture path

The roadmap deliberately converges with SAP's direction without depending on it:

| SAP direction | IIC alignment |
|---|---|
| Joule agents and agent interoperability | A2A + MCP already exposed |
| Cloud ALM as the operations hub | CALM as signal source; IIC as the "why and what to do" layer |
| Generative AI Hub / AI Core | Another origin under the same sovereignty policy (no code change in the graph) |
| BTP Kyma as the extension runtime | Validated bundle, waiting for an environment |
| Event-driven integration (Advanced Event Mesh) | AMQP 1.0 consumer, CloudEvents contract |

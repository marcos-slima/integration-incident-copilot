# Architecture Maturity Assessment

> **Review note.** Historical assessment at its stated baseline. See the [review register](../REVISAO.md) for current evidence and follow-up.

Scale: **1 Initial** (ad hoc) → **2 Developing** (practices exist, inconsistent) → **3 Defined** (documented, applied, repeatable) → **4 Managed** (measured and controlled) → **5 Optimized** (continuously improved from measurements).

Assessed at `cde10c9` (2026-10-21), for a **pre-production product**.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    subgraph L2["2 · Developing"]
        direction TB
        BA["Business"]
        CL["Cloud"]
        OB["Observability"]
        RE["Reliability"]
        FO["FinOps"]
    end
    subgraph L3["3 · Defined"]
        direction TB
        SA["Solution"]
        DA["Data"]
        SE["Security"]
        DO["DevOps"]
        GO["Governance"]
    end
    subgraph L4["4 · Managed"]
        direction TB
        SW["Software"]
        IN["Integration"]
        AI["AI"]
    end
    classDef d fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef f fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef m fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class BA,CL,OB,RE,FO d
    class SA,DA,SE,DO,GO f
    class SW,IN,AI m
```

| Dimension | Level | Justification | Next level requires |
|---|---|---|---|
| **Business Architecture** | 2 Developing | Problem, personas, KPIs and data sources defined; personas not validated with users; no pilot or measured value | Pilot with baseline MTTR; validated personas |
| **Solution Architecture** | 3 Defined | Explicit style, principles, quality scenarios, 21 ADRs, traceability matrix; generated diagrams | Architecture fitness functions measured in production |
| **Software Architecture** | 4 Managed | Clear contracts, patterns, invariants enforced by gates, ~1.94k tests at 84 % coverage | Type checker, import contracts, module split (TD-01/03) for 5 |
| **Integration Architecture** | 4 Managed | Canonical contract, five channels, idempotency, circuit breakers, contract drift, coverage map calculated from data | Real-tenant validation for all connectors; real broker run; trace context |
| **Data Architecture** | 3 Defined | Purpose-fit stores, migrations checked in CI, append-only guarantee, encryption | Retention, backups, partitioning; embedding-dependent thresholds re-measured |
| **AI Architecture** | 4 Managed | Deterministic-first design, real-pipeline model selection, prompt digest gating, statistical reranker gate, guardrails tested, sovereignty policy | Calibrated escalation; production model evaluated; online accuracy monitoring |
| **Security** | 3 Defined | Fail-closed policies, credential per surface, encryption, SAST/SCA/secret scan, RBAC tests | History purged; residual PR refs + KMS (RT-01/02); IdP + roles; DAST |
| **Cloud** | 2 Developing | Portable image, K8s bundle validated on k3d; Kyma not provisioned; manual service provisioning | Kyma deploy; IaC for BTP (Terraform `sap/btp`); managed data services |
| **DevOps** | 3 Defined | Strong CI with invariant gates, pre-commit, releases; CD manual; no image publishing | Automated delivery with environments, SBOM and signing |
| **Observability** | 2 Developing | Metrics, traces, SQL dashboards (tested) exist; no alerts, no central logs, no OTel | Alerts + SLOs + log shipping |
| **Reliability** | 2 Developing | Degradation paths designed and unit-tested; SPOFs known; no chaos, DR or load evidence | Load and chaos tests, DR drill, worker autoscaling |
| **FinOps** | 2 Developing | Budget, metering and cost metrics implemented; no real prices loaded, no spend data | Pilot spend data; cost dashboard; real prices |
| **Governance** | 3 Defined | ~90 DAs with prose, gates on decision registration, independent audits with tracked findings, GRC mapping | Decision outcomes reviewed against metrics (revisit criteria triggered by data) |

**Reading.** The architecture is **more mature in design (AI, software, integration) than in operation (cloud, observability, reliability, FinOps)**. That's typical for a product before its first production pilot, and it defines the roadmap: the near-term items in ch. 20 move every Level-2 dimension to Level 3.

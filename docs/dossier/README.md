# IIC — Architecture & Engineering Dossier

> **Purpose.** Make the architecture of the Integration Incident Copilot (IIC) **explicit, traceable and defensible**. The dossier answers *what was built* and, more importantly, *why it was built this way*. Every relevant claim points to code, configuration, a test, a measurement or a recorded decision (DA).

| Item | Value |
|---|---|
| Product | Integration Incident Copilot (`pyproject.toml` → `integration-incident-copilot` v1.4.0, MIT) |
| Evidence baseline | Reviewed local branch `feat/dfe-runtime-existing-kb` at `e57e42f8c654d25b28ae18cd4aa9a8a1672dc42b`, including relevant local edits. October R5 and earlier measurements keep their historical baseline. |
| Author / architect | Marcos Silva Lima |
| Language | English (product language). The Portuguese decision log `docs/DECISOES_DE_ARQUITETURA.md` remains the primary source of DA prose |
| Scope | 21 chapters, 21 thematic ADRs, an EN/PT-BR defense guide and EN/PT-BR presentation sources. |

[Open the local HTML index](html/index.html) · [Review register](REVISAO.md)

## Reading guide

| # | Chapter | Answers | Audience |
|---|---|---|---|
| 01 | [Executive Summary](01-executive-summary.md) | What is IIC, why it matters, where it stands | CxO, recruiters, clients |
| 02 | [Business Context](02-business-context.md) | Who uses it, for what, how value is measured | CxO, EA, clients |
| 03 | [Problem & Requirements](03-problem-and-requirements.md) | Problem, use cases, functional and non-functional requirements | EA, SA |
| 04 | [Architecture Vision](04-architecture-vision.md) | Context, C4 (L1–L3 + code map), runtime, deployment, data flow | All architects |
| 05 | [Solution Architecture](05-solution-architecture.md) | Style, principles, building blocks, quality scenarios, feature flags | SA, EA |
| 06 | [Software Architecture](06-software-architecture.md) | Components, source tree, patterns, why the code is shaped like this | Software architects, developers |
| 07 | [Integration Architecture](07-integration-architecture.md) | Inbound/outbound interfaces, resilience patterns, SAP positioning | Integration architects |
| 08 | [Data Architecture](08-data-architecture.md) | Datastores, schemas, vector/graph stores, protection, retention | Data/cloud architects |
| 09 | [AI Architecture](09-ai-architecture.md) | LLM, RAG, agents, guardrails, evaluation, deterministic vs probabilistic | AI architects |
| 10 | [Security Architecture](10-security-architecture.md) | Threat model, identity, authorization, secrets, open findings | Security architects |
| 11 | [Cloud & Infrastructure](11-cloud-and-infrastructure.md) | Environments, compute, networking, managed services, IaC status | Cloud/platform architects |
| 12 | [DevOps & CI/CD](12-devops-and-cicd.md) | Source control, pipelines, quality gates, release, deploy, rollback | DevOps/platform engineers |
| 13 | [Testing Strategy](13-testing-strategy.md) | Test pyramid, test types, AI evaluation, gaps | Developers, QA, AI architects |
| 14 | [Observability & Operations](14-observability-and-operations.md) | Logs, metrics, traces, dashboards, SLOs, alerts, runbooks | SRE / operations |
| 15 | [Performance & Scalability](15-performance-and-scalability.md) | Latency budget, bottlenecks, 10×/100×/1000× | Architects, CTO |
| 16 | [Resilience](16-resilience.md) | Failure modes, degradation, SPOFs, DR | Architects, SRE |
| 17 | [FinOps](17-finops.md) | Cost model, controls, local vs cloud vs AI Core | CIO, FinOps |
| 18 | [Technical Debt](18-technical-debt.md) | Debt register, shortcuts, "what I would change" | All |
| 19 | [Risks & Limitations](19-risks-and-limitations.md) | Risk register, dependencies, model/infra limits | CxO, EA |
| 20 | [Evolution Roadmap](20-evolution-roadmap.md) | Near/mid/target, candidate evolutions | CxO, EA |
| 21 | [Traceability Matrix](21-traceability-matrix.md) | Requirement → decision → code → test → runtime | All |

## Architecture Decision Records

The 21 thematic ADRs are in [`adr/`](adr/README.md). They consolidate the DA log, and the catalogue includes a DA → ADR map.

## Architect Interview & Architecture Defense Guide

[`defense/`](defense/README.md) contains the question bank (Levels 1–10, with short and deep answers, rationale, trade-offs, alternatives, evidence and follow-ups), the Architecture Defense Matrix, the Red Team review, the Maturity Assessment and the executive presentation talk track. A Portuguese (pt-BR) version for interviews in Brazil is in [`pt-BR/defense/`](pt-BR/defense/README.md).

## Executive presentation (deck sources)

[`presentation/`](presentation/README.md) holds the versioned sources of the slide decks (EN and pt-BR). The local HTML edition renders both decks in the order recorded by their manifests.

## Evidence conventions

The dossier applies the **Architecture as Evidence** chain:

`Business Requirement → Decision (DA) → Component → Technology → Configuration → Code → Test → Deployment → Runtime evidence`

| Tag | Meaning | Typical source |
|---|---|---|
| ✅ **Verified** | Read in the code at the baseline commit | `path/file.py::symbol` |
| 📏 **Measured** | Produced by a test, benchmark or real run, with a dated source | `tests/…`, `data/eval/…`, `docs/EVIDENCIA_K3D_2026-10-18.md` |
| 📄 **Documented** | Stated in a recorded decision or document, not re-measured here | `DA-nn`, `docs/…` |
| ⚠️ **Gap** | Not implemented, not validated against a real system, or only an assumption | named explicitly |

Rules followed while writing:

1. **The code wins.** When a document and the code differ, the code was used and the divergence is flagged.
2. **Evidence scope.** Describe implementation and configuration from the source, tests at the level exercised, and real-environment results only for the operation documented. List optional features and note when their verification remains pending.
3. **DA numbers are the decision IDs.** The 21 thematic ADRs consolidate the DAs; they do not replace them.

## Where the primary evidence lives

| Evidence | Location |
|---|---|
| Decision log (prose, PT) | `docs/DECISOES_DE_ARQUITETURA.md`, index in `CLAUDE.md` |
| Current technical view | `docs/ARCHITECTURE.md` (PT, source), `docs/en/ARCHITECTURE.md` (EN, translated at `812800c`) |
| Use cases with measured numbers | `docs/CASOS_DE_USO.md`, backed by `tests/test_casos_de_uso.py` |
| Quality gates | `scripts/quality_gate.py`, `packages/core/src/app/evaluation/gates.py`, `docs/QUALITY_GATES.md` |
| Kubernetes run | `docs/EVIDENCIA_K3D_2026-10-18.md` |
| Independent audits | `~/Documents/Integration-incident-copilot-Claude-Documents/AUDITORIA_TECNICA_IIC_2026-10-2*_R*.md` (R1–R5) |

The [ownership matrix](../REPOSITORY_OWNERSHIP.md) explains the split between IIC, Copilot Platform and FISC. The IIC compatibility checkout still resolves shared packages through local workspaces. See [CI by product](../CI_PRODUTOS.md).

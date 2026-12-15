# IIC — Architect Interview & Architecture Defense Guide

> **Review note.** The metrics below are dated historical results. Read the current [review register](../REVISAO.md).

> Portuguese version for interviews in Brazil: [`../pt-BR/defense/`](../pt-BR/defense/README.md).

A simulated **Architecture Review Board / Technical Deep Dive**. Questions get progressively harder, from executive (Level 1) to pressure questions (Level 10). The goal is to understand the reasoning well enough to answer questions that are *not* in this guide, not to memorise answers.

## Contents

| File | Level | Audience it simulates |
|---|---|---|
| [01 Executive questions](01-executive-questions.md) | L1 | CIO, CTO, client sponsor, recruiter |
| [02 Architecture questions](02-architecture-questions.md) | L2 | Enterprise / solution architect |
| [03 Software questions](03-software-questions.md) | L3 | Software architect, senior developer |
| [04 Integration questions](04-integration-questions.md) | L4 | Integration architect (SAP BTP / Integration Suite) |
| [05 AI questions](05-ai-questions.md) | L5 | AI architect, ML engineer |
| [06 Data questions](06-data-questions.md) | L6 | Data / cloud architect |
| [07 Security questions](07-security-questions.md) | L7 | Security architect, CISO |
| [08 DevOps questions](08-devops-questions.md) | L8 | DevOps / platform engineer |
| [09 Reliability & scalability questions](09-reliability-scalability-questions.md) | L9 | SRE, cloud architect |
| [10 Cost questions](10-cost-questions.md) | — | FinOps, CIO |
| [11 Red-team challenge questions](11-red-team-challenge-questions.md) | L10 | Principal architect / CTO under pressure |
| [12 Architecture Defense Matrix](12-architecture-defense-matrix.md) | — | One-page revision sheet |
| [13 Red Team Architecture Review](13-red-team-review.md) | — | Self-critique with severity |
| [14 Architecture Maturity Assessment](14-maturity-assessment.md) | — | Maturity per dimension |
| [15 Executive Presentation](15-executive-presentation.md) | — | 10–15 minute talk track |

## Answer framework

Every answer starts with a **short answer** and points to **evidence**. The other parts appear where the question calls for them; for central questions, all of them are present:

| Part | Purpose | Length |
|---|---|---|
| **Short answer** | What you say first | 30–60 s |
| **Deep answer** | If they say "go deeper" | 2–5 min |
| **Rationale** | Why the decision was taken | — |
| **Trade-offs** | What was given up; say it before they find it | — |
| **Alternatives / why not** | Shows the decision was a choice | — |
| **Evidence** | Code, test, measurement or DA/ADR you can point to | — |
| **Follow-ups** | What the interviewer will likely ask next | — |

## Five rules for defending IIC

1. **Lead with the principle, then the mechanism, then the evidence.** "Deterministic first. The rule engine answers known errors before any LLM call. UC-01 shows IDoc 51 answered with zero LLM calls."
2. **Separate what is validated from what is designed.** Say "validated on k3d" and "designed for Kyma, not yet applied". Confusing the two is how credibility is lost.
3. **Name the trade-off before they do.** Every choice gave something up; owning it shows it was a decision, not an accident.
4. **Use numbers only when you can cite their source.** 17/17 promptfoo (2026-10-13); Hit@1 0.978 at n=90, not significant; 1,943 tests, 84 % coverage (R5); HPA 1→2 on k3d.
5. **"I don't know yet, and here is how I would find out"** is a strong answer. Examples: load test, Kyma evaluation, calibration dataset.

## Numbers to know by heart

| Fact | Value | Source |
|---|---|---|
| Connectors | 10 (5 SAP families + 4 SaaS + APIM) | `packages/core/src/app/connectors/__init__.py` |
| Channels | REST sync/async, CloudEvents webhook, AMQP 1.0, MCP, A2A | ch. 07 |
| Rules | 28 (22 in code + 6 from SKOS) | `packages/core/src/app/agent/rules.py`, `packages/core/src/app/ontology/error_codes.ttl` |
| Canonical model | `qwen3.6:35b-a3b`, 17/17 promptfoo | `data/eval/promptfoo_baseline.json` |
| Reranker | `mmarco-mMiniLMv2-L12-H384-v1`; n=90 Hit@1 0.978, not significantly different | `docs/RERANKER_BENCHMARK.md` |
| Tests / coverage | 1,943 / 84 % (floor 80 %) | Audit R5 |
| Quality gates | 23 | `scripts/quality_gate.py` |
| Decisions | ~90 DAs → 21 ADRs | `docs/DECISOES_DE_ARQUITETURA.md`, `docs/dossier/adr/` |
| Kubernetes proof | k3d: rollout, probes, 401, rule and LLM diagnoses, HPA 1→2 | `docs/EVIDENCIA_K3D_2026-10-18.md` |
| Local LLM latency | ~22 s average per promptfoo case (sequential) | `data/eval/promptfoo_qwen36_results.json` |
| Concurrency | 4 diagnoses per pod; HPA 2–6 | `packages/core/src/app/agent/graph.py`, `deploy/kyma/hpa.yaml` |

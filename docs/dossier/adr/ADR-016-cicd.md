# ADR-016 — CI/CD: GitHub Actions with Machine-Verified Invariants ("Documentation as Tested Code")

| Status | Consolidates | Related |
|---|---|---|
| Accepted; CD pending | Informal note 7, DA-38, DA-51, DA-53, DA-58, DA-59, audits R1–R5 process | ADR-017, ADR-018 |

## Context

The project is built by one architect with several AI coding agents. The strongest claims in the README ("10/10 in promptfoo", "hit@1 0.923", "45 dashboard queries", migrations) were verified once by hand and never again; nothing in CI would break if they regressed (DA-51). Documentation described code that did not exist (removed `docs/UC_*`). An AI-generated change once overwrote work from a parallel session.

## Decision

- **GitHub Actions**, two workflows:
  - `tests.yml`: lint/format, pytest with an 80 % coverage floor, `pip-audit` + bandit + gitleaks, compose smoke, RAG quality on real Qdrant, Neo4j smoke, frontend build, docker build.
  - `quality.yml`: 24 deterministic gates on every push/PR plus nightly; migrations + dashboard queries on Postgres; manual LLM evaluation.
- **Quality gates turn claims into invariants:** DA index/prose/registration, `file.py::symbol` references and env vars cited in docs, prompt digest vs measured baseline, reranker significance, connector reachability across 9 surfaces, coverage map, i18n, deployed-model evaluation.
- **Pre-commit** (ruff, format, gitleaks, YAML, large files). Conventional Commits with DA/finding IDs.
- **CD stays manual** until a production environment exists.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | GitHub Actions + invariant gates in the test suite | Chosen (DA-51) |
| B | Unit tests + coverage only | Previous state; insufficient (DA-51) |
| C | Human review checklists | Not viable with one maintainer |
| D | Full CD to Kyma now | No environment available |
| E | GitLab CI / Azure DevOps / SAP CI/CD service | Dossier analysis; repo is on GitHub |

## Evaluation Criteria

Catch drift between code, docs and measurements · Feasibility without LLM/GPU in CI · Single-maintainer workload · Speed of feedback.

## Selected Option

**A.**

## Rationale

- "Testing everything in CI" is not possible without an LLM and infrastructure, so the gates split into deterministic checks (seconds, every push), service-backed checks (CI containers) and LLM evaluation (manual, with an explicit "NOT EXECUTED").
- A gate is added whenever a class of drift has bitten once. This scales review capacity without headcount.

## Trade-offs

| Gained | Given up |
|---|---|
| Drift is caught mechanically | Gate maintenance cost (~1.95k-line module) |
| Honest "not executed" signalling | LLM quality not gated on every push |
| Fast feedback | No automated delivery yet |

## Consequences

- Documentation can be cited as evidence because gates keep its code references valid.
- Independent audits (R1–R5) complement gates for design-level issues; findings are tracked to fix commits.

## Risks

- No DAST, image scan, history secret scan, SBOM/signing, or registry push.
- Gate hermeticity issues (needs `.git`, IIC-AUD-309).
- Non-monotonic tags (TD-19).

## Evidence

- ✅ `.github/workflows/tests.yml`, `.github/workflows/quality.yml`, `.pre-commit-config.yaml`
- ✅ `scripts/quality_gate.py`, `packages/core/src/app/evaluation/gates.py`, `tests/test_quality_gate.py`
- 📏 Gate run 2026-10-21: 23 gates, 0 FAIL from the code base, 2 WARN (`reranker_invariant`, `deployed_model_evaluated`)

## Revisit Criteria

- First production environment → deploy job with GitHub environments and approvals, or GitOps (Argo CD/Flux) on Kyma.
- Team grows → required reviewers, CODEOWNERS, type checker and import contracts as gates.
- Self-hosted GPU runner available → schedule `llm_eval` nightly.

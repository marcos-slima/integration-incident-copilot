# Level 8 — DevOps Questions

## Q8.1 — Explain your CI/CD.

**Short answer.** The IIC branch has two main GitHub Actions workflows. The reusable shared-artifacts check verifies compatibility packages. Official shared releases belong to Copilot Platform.
- `tests.yml`: lint and format, about 1.94k tests with an 80 % coverage floor, pip-audit + bandit + gitleaks, a compose smoke test, RAG quality against a real Qdrant, a Neo4j smoke test, a frontend build and a Docker build.
- `quality.yml`: 24 deterministic gates on every push and nightly, Alembic migrations plus the 45 dashboard queries on a real Postgres, and a manual LLM evaluation.

CI is automated; delivery is manual for now, because there's no production environment yet.

**Deep answer: what makes it unusual.** The gates turn documentation and measurement **claims** into build failures:
- a DA referenced in code but not indexed;
- a `file.py::symbol` in docs that no longer exists;
- an env var cited in docs that the code doesn't read;
- a prompt changed without re-evaluation;
- a connector missing one of its 9 surfaces;
- a reranker change without statistical evidence.

I added a gate every time a class of drift bit me once.

**Evidence.** ADR-016; ch. 12.

---

## Q8.2 — What happens after a commit?

**Short answer.** Pre-commit runs ruff, formatting, gitleaks and YAML checks locally. A push or PR triggers both workflows; the changes selector controls job scope, and the configured status jobs summarize results. A release PR updates the changelog and tags. Deployment is `scripts/k3d-validate.sh` for pre-production and `kubectl apply -k deploy/kyma` with an immutable tag for Kyma.

**Self-critique.** No registry push, SBOM or signing yet; k3d validation isn't in CI; tags `v2.0.x` predate `v1.4.0` and need cleaning up.

---

## Q8.3 — What are your quality gates?

**Short answer.** Twenty-four registered checks; the main families are:
- **Evaluation data:** dataset schema, difficulty mix, corpus coverage.
- **AI invariants:** reranker significance, promptfoo configs, LLM baseline, deployed-model evaluation, prompt digest.
- **Decision log:** DAs documented, registered, unique, index current, candidate freshness.
- **Docs integrity:** markup, code references, env vars.
- **Product surfaces:** connector reachability, coverage map, i18n and product import boundaries.

Plus coverage ≥ 80 %, `alembic check`, and the dashboard SQL.

**Evidence.** `scripts/quality_gate.py`; `packages/core/src/app/evaluation/gates.py`.

---

## Q8.4 — How do you roll back?

**Short answer.** Application: `kubectl rollout undo`. Immutable image tags make it exact, and readiness gating means a bad version never receives traffic, because `/ready` returns 503 if its dependencies are unhealthy. Schema: forward-fix by default, with Alembic downgrades available. I removed a "rollback endpoint" (DA-82) because it didn't actually roll anything back. A placebo is worse than an honest gap.

---

## Q8.5 — How do you handle failed deployments?

**Short answer.** A rolling update keeps old pods serving while new ones fail readiness. Liveness restarts crashed pods. The k3d script checks rollout, probes, auth and real diagnoses before I'd promote. Missing pieces for production: progress-deadline alerts and automated rollback on readiness failure.

---

## Q8.6 — How do you ship safely as a single maintainer working with AI coding agents?

**Short answer.** Through machine-checked invariants. `CLAUDE.md` and `AGENTS.md` list the decisions agents must not change without a DA, the gates catch drift, and the diagrams are generated from code. Independent audits (R1–R5) review design, with numbered findings tracked to fix commits. I learned this after an AI-generated change overwrote work from a parallel session.

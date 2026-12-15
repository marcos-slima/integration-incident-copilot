# 12 — DevOps & CI/CD

> **Review note.** Workflow definitions were read from the local working tree. This review does not establish remote job results or rulesets. [Tests workflow](../../.github/workflows/tests.yml) · [Quality workflow](../../.github/workflows/quality.yml).

IIC is maintained by one architect working with several AI coding agents (Claude Code, Codex, OpenCode, Copilot). The DevOps design reflects that: **repeatable checks complement owner review.** Invariants, gates and generated diagrams help detect drift.

## 12.1 Delivery flow (as implemented)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    DEV["Developer<br/>+ AI agents"] --> PC["pre-commit<br/>ruff · format<br/>gitleaks · yaml"]
    PC --> PR["Push / PR<br/>master/main"]
    PR --> T["tests.yml<br/>lint · pytest ≥80 %<br/>security · smoke<br/>RAG · Neo4j · UI · build"]
    PR --> Q["quality.yml<br/>24 gates<br/>migrations + dashboards"]
    T --> SH["shared-artifacts<br/>compatibility distribution"]
    SH --> REL
    T --> REL["Release PR<br/>CHANGELOG · tag"]
    Q --> REL
    REL --> K3D["k3d validate<br/>manual"]
    K3D --> KY["Kyma apply -k<br/>manual · not yet run"]
    KY --> OBS["/ready · metrics<br/>Langfuse"]
    classDef auto fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef man fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef gap fill:#fffbe6,stroke:#c9a92b,color:#1a1a1a,stroke-dasharray: 4 3
    class PC,T,Q auto
    class DEV,PR,REL,K3D man
    class KY,OBS gap
```

Green = automated, amber = manual, dashed = not yet executed. **Continuous integration is automated; continuous delivery is not.** That gap is deliberate while no production environment exists.

## 12.2 Source control strategy

| Aspect | Practice | Evidence |
|---|---|---|
| Repository | The IIC integrates shared compatibility snapshots and owns product delivery. Copilot Platform owns official shared releases; the FISC repository owns fiscal delivery. | [Ownership](../REPOSITORY_OWNERSHIP.md) |
| Branching | `master` + short-lived feature/fix branches (`feat/*`, `fix/*`, `docs/*`); PRs into `master` | `git branch -a`; merged PRs #4–#8 |
| Commit convention | Conventional Commits plus decision/finding IDs in the scope, e.g. `fix(IIC-AUD-303): …`, `feat(DA-80): …` | `git log` (fix 147, feat 120, docs 123) |
| Traceability | Every behavioural change cites a DA; gate `da_registered` fails if code cites a DA missing from the index | `packages/core/src/app/evaluation/gates.py` |
| Releases | Keep a Changelog; release PRs (`chore(release): 1.3.0 (#6)`, `1.4.0 (#7)`); semantic version in `pyproject.toml` (1.4.0) | `CHANGELOG.md` |

⚠️ **Tag hygiene.** Tags `v2.0.0` and `v2.0.1` (2026-09-15) predate `v1.4.0` (2026-10-20), while `pyproject.toml` says 1.4.0. The version history is not monotonic, so the stray tags should be removed or explained.

## 12.3 Code review model

| Layer | What it catches |
|---|---|
| AI-assisted authoring with project invariants (`CLAUDE.md`, `AGENTS.md`) | Agents are told which decisions must not change without a DA |
| Machine gates (below) | Drift between code, docs, DAs, prompts, datasets, connectors, diagrams |
| Independent audits R1–R5 (read-only, numbered findings `IIC-AUD-nnn`, severity, evidence) | Design and correctness issues the gates cannot see |
| Owner review of each PR | Final accountability |

Honest limitation: there is no second human reviewer. The audits partially compensate, and each finding is tracked to a fix commit (e.g. `c641d23` closes IIC-AUD-301/302/305).

## 12.4 CI pipelines

### `tests.yml` — on push, PR and manual dispatch

| Job | Steps | In IIC CI aggregate |
|---|---|---|
| `test` | `uv sync --dev --extra prometheus` → `ruff check` → `ruff format --check` → `pytest -m "not integration" --cov=app --cov-fail-under=80` | Yes |
| `security` | `pip-audit` (CVEs in the lock), `gitleaks` (working tree), Bandit over the shared Python source, reports uploaded as artifacts | Yes |
| `compose-smoke` | Minimal `.env` → `docker compose up -d api qdrant` → wait for `/health` → tear down | Yes |
| `rag-quality` | Ingest the eval corpus into a real Qdrant service → `pytest -m rag_quality` (fastembed, no Ollama) | Yes |
| `neo4j-smoke` | Real Neo4j service container → `pytest -m neo4j_smoke` | Yes |
| `frontend` | Node 22: typecheck, oxlint, `vite build` | Yes |
| `docker-build` | `docker build .` (proves the image builds from a clean clone) | Yes |

The reusable `shared-artifacts` job checks compatibility distribution in the IIC aggregate. The historical fiscal job is manual. Scope-based skips and remote branch protections have separate semantics. [CI by product](../CI_PRODUTOS.md).

### `quality.yml` — push, PR, nightly `03:17 UTC`, manual

| Job | What it verifies |
|---|---|
| `deterministic` | `scripts/quality_gate.py`: 24 gates, including dataset schema and difficulty mix, corpus coverage, reranker invariant (McNemar test), promptfoo configs, LLM baseline, deployed-model evaluation, index manifest, DA index/prose/registration/uniqueness, prompt digest, docs markup, `file.py::symbol` references, env vars, connector reachability (9 surfaces), connector coverage, UI and content i18n |
| `migrations_and_dashboards` | Postgres 16 service → `alembic upgrade head` on an empty DB → `alembic check` (ORM == migrations) → runs the **45 SQL queries** used by the Grafana dashboards |
| `llm_eval` | promptfoo on a runner with Ollama + Qdrant; **manual only** (`workflow_dispatch`) because it needs a model |

**Quality gates as a design tool.** A gate is added whenever a class of drift has bitten once. Examples: the removed `docs/UC_*` files described a graph that did not exist, which led to `tests/test_diagramas.py`; connectors were reachable from only some surfaces, which led to `connector_reachable`; a prompt was edited without re-evaluation, which led to `prompt_digest_measured`.

## 12.5 Build and artefacts

| Artefact | Produced by | Stored |
|---|---|---|
| Container image | `Dockerfile` (multi-stage) | CI builds only. ⚠️ No push to a registry, no SBOM, no signature |
| SPA bundle | `npm ci && npm run build` (Docker stage) | Inside the image |
| Quality and security reports | CI | Workflow artefacts |
| Evaluation baselines | promptfoo, reranker benchmark | `data/eval/*.json` (versioned) |

## 12.6 Deployment, promotion and rollback

| Step | Today | Target |
|---|---|---|
| Deploy to k3d | `scripts/k3d-validate.sh` (build → load image → `kubectl apply -k deploy/local` → rollout → probes → smoke diagnoses) | Run in CI on a kind/k3d runner |
| Deploy to Kyma | `kubectl apply -k deploy/kyma` with immutable image tag | GitOps (Argo CD / Flux) or a GitHub Actions deploy job with an environment approval |
| Promotion | Manual, same image tag across environments | Tag promotion with environment gates |
| Application rollback | `kubectl rollout undo` (K8s native; immutable tags make it exact) | Same, automated on failed readiness |
| Schema rollback | Alembic downgrades exist per revision; forward-fix preferred | Expand/contract migrations for zero-downtime |
| Failed deployment handling | Readiness gate (`/ready` 503) keeps bad pods out of the Service; RollingUpdate keeps old pods serving | Add progress deadline alerts |

DA-82 created `snapshot_table`/`rollback_log` and a rollback endpoint. The endpoint was **removed** because it did not roll anything back, so only the schema remains (documented in the DA index). That is an example of the project retracting a feature rather than shipping a placebo.

## 12.7 Mapping to the reference flow

| Reference step | IIC status |
|---|---|
| Developer → Git commit | ✅ pre-commit hooks |
| Pull request → code review | ✅ PRs; single owner + audits |
| Quality gates | ✅ 24 deterministic gates + coverage floor |
| Security scan | ✅ SAST, SCA, secrets (tree + full history, 2026-10-21); ⚠️ no DAST, no image scan |
| Unit tests | ✅ ~1.94k tests |
| Build → artefact | ✅ build; ⚠️ no registry push |
| Deploy → integration tests | ✅ compose smoke, RAG/Neo4j smoke; k3d manual |
| Validation → production | ⚠️ manual, not yet executed on Kyma |
| Observability | ✅ instrumented; ⚠️ no alerting rules |

## 12.8 Improvement backlog

1. Push signed images with an SBOM (`docker buildx` + cosign + syft) to GHCR on tagged releases.
2. Run `k3d-validate.sh` in CI on a k3d-capable runner (closes the "k3d manual" gap).
3. Add DAST (ZAP baseline against the compose stack), image scanning (Trivy) and a full-history gitleaks scan.
4. Expand the incremental mypy gate (IIC-AUD-316) and add an import-linter contract for the layers in chapter 06.
5. Add a deploy job with GitHub environments (`staging`, `production`) and required approvals.

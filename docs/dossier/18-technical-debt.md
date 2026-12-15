# 18 — Technical Debt

> **Review note.** October audit findings are historical. Current dispositions above use this checkout where the source was verified.

Debt is recorded honestly, with its origin and the trigger for paying it. Sources: the code at `cde10c9`, independent audits R1–R5 (`IIC-AUD-nnn`), and the "limitations" sections of each DA.

## 18.1 Debt register

| ID | Debt | Type | Origin / why it was accepted | Interest paid today | Pay-off trigger | Ref |
|---|---|---|---|---|---|---|
| TD-01 | `packages/core/src/app/agent/nodes.py` (~1.6k lines) mixes node functions, guardrails, evidence, web search, XAI | Design | Kept the pipeline readable in one place during fast iteration | Harder reviews; merge conflicts with parallel AI sessions | Next guardrail change | ch. 06 |
| TD-02 | `packages/core/src/app/admin/routes.py` (~1.65k lines) and `packages/core/src/app/evaluation/gates.py` (~1.95k lines) | Design | Feature-by-feature growth | Navigation cost | Next admin feature | — |
| TD-03 | Internal layer contracts and incremental typing | Process | DA-95 now enforces product import boundaries | Shared-core layers still rely on conventions | Before broader team ownership | `architecture/boundaries.toml` |
| TD-04 | Global `settings` singleton instead of injected config | Design | Simple for a monolith; tests patch it | Test isolation needs care (`tests/conftest.py`) | Multi-tenant config | IIC-AUD-029 |
| TD-05 | Graph watchdog does not cancel the worker thread | Implementation | Python threads cannot be killed safely | A hung call holds a slot | Move LLM calls to async with cancellation | ch. 15 |
| TD-06 | Per-diagnosis budget ledger is in memory per process | Implementation | One diagnosis runs on one replica | None today | Distributed or resumable runs (checkpointing across pods) | DA-67 |
| TD-07 | Escalation thresholds 0.45 / 0.62 not calibrated | Data/ML | Explicit starting hypotheses | Possibly too much or too little HITL | First 500 verified incidents | DA-44 |
| TD-08 | `REFERENCE_FALLBACK_THRESHOLD = 0.665` valid only for `nomic-embed-text`; Kyma uses fastembed | Data/ML | Measured once, at 26 % corpus completeness | Wrong fallback behaviour on Kyma | Before Kyma go-live | ch. 09 |
| TD-09 | Reranker benchmark saturated (15-document corpus) | Data/ML | Small curated corpus | Model choices cannot be validated | Corpus > 50 documents or harder queries | `docs/RERANKER_BENCHMARK.md` |
| TD-10 | DA-80 NER validator not wired; spaCy not in the lock | Dead code | Delivered as a module, never integrated | False sense of protection | Wire or delete | IIC-AUD-206 |
| TD-11 | `tenant_id` persisted in `incidents.tenant_id`; isolation is not fail-closed across all queries | Misleading API | Prepared for multi-tenancy | Multi-tenant isolation still pending (DA-79) | Remove or implement | IIC-AUD-208 |
| TD-12 | DA-82 is schema-only; DA-86 version routes switch relational metadata without restoring vector content | Schema/operation | Separate deployment and knowledge histories | Clarify operator workflow before treating rollback as recovery | Demonstrate end-to-end restore | `packages/core/src/app/admin/routes.py` |
| TD-13 | Earlier post-report ontology placement corrected in DA-64 | Opt-in runtime | Enrichment now runs before report | Validate taxonomy and output in the target environment | Before enabling in an operated deployment | `packages/core/src/app/agent/graph.py` |
| TD-14 | `llm_credentials_master_key` column in `llm_runtime_config` | Security design | Runtime config mirrored every setting | Risk if populated | Immediately | ch. 10 |
| TD-15 | Kyma worker readiness and Redis secret handling require verification | Ops | Current manifest expands `REDIS_URL` into RQ arguments and declares no worker liveness probe | Verify secret exposure, failure visibility and alerts | Before managed Kyma | `deploy/kyma/worker.yaml` |
| TD-16 | Resolved: `mcp>=2.0,<3`; ruff/uv/langchain-openai pinned (IIC-AUD-307/312/313) | Build | Floors set early | Fresh installs can break | Next lock refresh | IIC-AUD-307/312 |
| TD-17 | CVEs closed; history purged 2026-10-21; residual GitHub-managed `refs/pull/*` accepted (IIC-AUD-204) | Security | — | Residual refs cannot be updated by push | GitHub Support purge; KMS (TD-14) | IIC-AUD-203/204 |
| TD-18 | Docs drift fixed for IIC-AUD-207/211/212/214 (SECURITY STRIDE/digest, TCO model, README metrics, EN headers); gates cover links/symbols/env | Documentation | Docs grow faster than gates cover prose | Credibility in reviews | Before publishing externally | IIC-AUD-207/211/212/214 |
| TD-19 | Version tags not monotonic (`v2.0.x` older than `v1.4.0`) | Release | Early tagging experiments | Confusing provenance | Next release | ch. 12 |
| TD-20 | No image push, SBOM, signing; CD manual | Delivery | No production yet | Manual, error-prone deploys | First customer pilot | ch. 12 |
| TD-21 | No alert rules, no central logs, no OTel context | Ops | Observability built for development | Slow detection in production | Before pilot | ch. 14 |
| TD-22 | No retention or backup | Data | — | Unbounded growth; data-loss risk | Before pilot | ch. 08, 16 |
| TD-23 | APIRule `v1beta1` with `noop` | Platform | Kyma access never granted; app-level auth | Migration needed anyway | First Kyma deploy | ch. 11 |

## 18.2 Shortcuts and temporary decisions (made consciously)

| Decision | Why it was acceptable | Exit criterion |
|---|---|---|
| Single worker replica | Volume is low; events are durable in Redis | Queue backlog SLO |
| Kyma profile without Postgres | Public demo profile; avoids storing customer data | Any real customer pilot |
| Escalation thresholds as hypotheses | Better to ship a transparent rule than no gate | Calibration dataset |
| Demo-mode connectors | Real tenants unavailable for most vendors | Tenant access per connector |
| Gate `deployed_model_evaluated` as WARN, not FAIL | Evaluating cloud models needs credentials in CI | Cloud evaluation run |
| Web search via a free DuckDuckGo endpoint | Opt-in, policy-gated | Enterprise search API if adopted |

## 18.3 What I would change if I rebuilt the IIC today

1. **Start with the incident fingerprint and deduplication.** I built *diagnose one incident well* first. At scale the real problem is *don't diagnose the same failure 500 times*. A correlation key (interface + identifier + error code + time window) at intake would shape the queue, the cache, the cost model and the GraphRAG memory from day one.
2. **Make the escalation signal a first-class, calibrated model from the start.** I added it at DA-44 and moved it before the LLM call at DA-75. Designing the pipeline around *"is there enough evidence to spend an LLM call?"* from the beginning would have avoided rework, and would have produced a calibration dataset as a by-product of the verification loop.
3. **Split `nodes.py` early and enforce layers with a contract.** The pieces are clean (guardrails, evidence, web search, XAI); keeping them in one file was convenience that turned into review cost. I would add an import-linter contract and a type checker in week one.
4. **Async-first LLM calls with real cancellation.** The thread-pool + watchdog design works, but it cannot cancel a stuck call. An async gateway with cancellable HTTP clients would make timeouts exact and free slots immediately.
5. **Fewer features, deeper validation.** Several DAs (ontology phases, NER, rollback tables, A/B tables) landed as modules before being wired end to end. With hindsight I would require *"exercised on the real path + validated against a real system"* as the definition of done, which the audits ended up enforcing after the fact.
6. **Treat secrets and the master key as external from day one.** An external secret store and KMS-wrapped Fernet keys would have avoided both the history findings and the master-key column.
7. **OpenTelemetry instead of a tracing SDK alone.** Langfuse is excellent for LLM traces, but OTel context propagation would let IIC traces join CPI/ITSM traces, which is the whole point for integration incidents. Langfuse can ingest OTel.
8. **Keep what worked:** the deterministic-first pipeline, evidence over self-assessment, the fail-closed sovereignty policy by real origin, the single gateway, documentation tested by gates, and the DA discipline. None of these would change.

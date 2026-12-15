# 13 — Testing Strategy

## 13.1 Philosophy

1. **Test the real graph, substitute only the edges.** Use-case tests run the compiled LangGraph with only Qdrant and the LLM replaced. Where the LLM **must not** be called, the substitute fails the test if it is called (`tests/test_casos_de_uso.py`).
2. **Numbers in documents come from tests.** `docs/CASOS_DE_USO.md` cites values produced by tests, and the gates check the document's code references.
3. **Infrastructure tests run against real services in CI** (Qdrant, Neo4j, Postgres), not only fakes.
4. **Probabilistic parts are evaluated, not unit-tested.** LLM quality is measured with promptfoo on the real pipeline; retrieval quality with IR metrics.

## 13.2 Test pyramid (as built)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    U["<b>Unit & component</b><br/>~1.9k tests · mocks<br/>httpx.MockTransport<br/>fake Neo4j session"]
    G["<b>Graph / use case</b><br/>real LangGraph<br/>stubbed Qdrant + LLM<br/>UC-01…UC-09"]
    I["<b>Integration (CI services)</b><br/>Qdrant RAG quality<br/>Neo4j smoke · Postgres<br/>compose /health"]
    E["<b>System</b><br/>k3d: probes · auth<br/>rule + LLM diagnoses<br/>HPA"]
    A["<b>AI evaluation</b><br/>promptfoo 17 cases<br/>RAG eval 110 items<br/>reranker McNemar"]
    U --> G --> I --> E
    G -.-> A
    classDef t fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef m fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef a fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    class U,G,I t
    class E m
    class A a
```

| Metric | Value | Source |
|---|---|---|
| Test files | 129 | October 2026 dossier snapshot |
| Tests | 1,943 (1,943 passed, 21 skipped, 17 deselected) | 📏 audit R5 at `90ddb67` |
| Line coverage | 84 % (floor 80 % enforced in CI) | 📏 audit R5; `.github/workflows/tests.yml` |
| Markers | `integration`, `rag_quality`, `neo4j_smoke`, `postgres_smoke`, `browser` | `pyproject.toml` |

## 13.3 Coverage by test type

| Type | How it is done in IIC | Representative evidence |
|---|---|---|
| **Unit** | Pure functions (guardrails, escalation, routing, redaction, calibration, budget, diff) | `tests/test_escalation.py`, `tests/test_llm_routing.py`, `tests/test_redaction.py`, `tests/test_contracts_diff.py` |
| **Component** | Each connector against recorded HTTP bodies (cassettes) via `httpx.MockTransport` | `tests/cassettes/*.json` (9 vendor responses), `tests/test_connectors.py`, `tests/test_cap_connector.py` |
| **Contract (provider-side)** | Strict CloudEvents envelope; A2A JSON-RPC; MCP tool schema; `DiagnosisResponse` fields | `tests/test_events.py`, `tests/test_a2a.py`, `tests/test_mcp.py` |
| **Contract (consumer-side, SAP)** | OData `$metadata` drift detection end-to-end against real Postgres | `tests/test_contracts_e2e.py`, `tests/test_contracts_odata.py` |
| **API** | FastAPI `TestClient` per surface; auth matrix across all endpoints | `tests/test_api.py`, `tests/test_rbac_comprehensive.py` |
| **Use case / E2E (in-process)** | Real graph, stubbed edges, nine scenarios | `tests/test_casos_de_uso.py` |
| **Integration (real services)** | Qdrant RAG quality, Neo4j smoke, Postgres checkpointing and migrations | CI jobs `rag-quality`, `neo4j-smoke`; `tests/test_checkpointing_postgres.py`; `migrations_and_dashboards` |
| **UI** | Playwright browser tests for the admin UI (skipped without Chromium); CSP checks | `tests/test_admin_ui_browser.py`, `tests/test_admin_ui_csp.py` |
| **Deployment** | Manifest assertions (probes, resources, security context), k3d overlay, compose smoke | `tests/test_kyma_manifests.py`, `tests/test_local_overlay.py` |
| **Resilience** | Qdrant/Neo4j down, graph timeout, circuit breaker with Redis, connector fallback | `tests/test_da65_rag_degradation.py`, `tests/test_nodes_graph_degradation.py`, `tests/test_graph_timeout.py`, |
| **Security** | Auth, brute force, injection, web egress, sovereignty, crypto, CSP | `tests/test_security.py`, `tests/test_prompt_injection.py`, `tests/test_llm_gateway.py`, `tests/test_evidence_crypto.py` |
| **Determinism** | Cross-provider seed/temperature handling | `tests/test_determinism_cross_provider.py` |
| **Documentation** | Diagrams vs code; quality gates themselves tested | `tests/test_diagramas.py`, `tests/test_quality_gate.py` (124 tests) |
| **Performance / load** | `packages/core/src/app/scripts/load_test.py` (p50/p95/p99, TPS, success rate); 3 tests on the harness itself | `tests/test_load_testing.py`; ⚠️ no recorded load-test result |
| **Regression** | Full suite on every push; nightly deterministic gate | CI |
| **AI evaluation** | promptfoo (17 real-pipeline cases, guardrail traps); RAG eval (Hit@1, MRR@5, nDCG@5); reranker significance test | `promptfooconfig.yaml`, `data/eval/`, gate `reranker_invariant` |
| **Hallucination tests** | Unknown identifier must not get high confidence; invented source must be discarded; "wrong-cause traps" (e.g. "OData changed contract after patch — not a timeout") | `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada`; promptfoo cases |
| **Prompt evaluation** | Prompt digest pinned to a measured baseline; any change forces re-evaluation | `data/eval/prompt_baseline.json`, gate `prompt_digest_measured` |

## 13.4 What is not tested, or tested weakly

| Gap | Risk | Recommendation |
|---|---|---|
| Connectors against real tenants (except ServiceNow, Salesforce, CAP, RFC logon) | Real-mode schema mismatches | Recorded-from-tenant cassettes per connector; scheduled live smoke in a sandbox tenant |
| AMQP against a real Solace/AEM broker | Disposition/DMQ behaviour unverified | Solace PubSub+ standard container in CI |
| Load and stress with real results | Unknown p95 under concurrency; the roadmap target "p95 ≤ 15 s" conflicts with ~22 s average per promptfoo case | Run `load_test.py` against k3d with rule-only and LLM-mix profiles; publish results |
| Kyma model (`gpt-4o-mini`/Azure) quality | Production quality unmeasured; accepted exception in `promptfoo_baseline.json` with owner and review by 2027-01-31 (IIC-AUD-217) | promptfoo run with cloud credentials; expired exception becomes FAIL |
| Coverage concentration | 84 % overall; measured 2026-10-21: `packages/core/src/app/llm` 90 %, `packages/core/src/app/agent` 90 %, `packages/core/src/app/events` 85 % (IIC-AUD-215) | CI enforces an overall 80 % test coverage floor; individual modules are inspected separately |
| Environment-dependent failures (AMQP test with SSL-less proton; gate without `.git`) | Flaky outside CI | IIC-AUD-309/310 fixes |
| Type safety | mypy adopted incrementally on 9 contract/config/quality modules; legacy `packages/core/src/app/` not covered yet (IIC-AUD-316) | Expand `[tool.mypy].files` module by module; do not add `ignore_errors` |
| Mutation testing | Guardrail tests may pass with weakened conditions | mutmut on `nodes.py` guardrails and `escalation.py` |

## 13.5 How to run

```bash
uv run pytest -m "not integration" --cov=app            # CI default
uv run pytest -m rag_quality                            # needs Qdrant + EMBEDDING_BACKEND=fastembed
uv run pytest -m neo4j_smoke                            # needs Neo4j
uv run python scripts/quality_gate.py                   # 24 gates
npx promptfoo@0.124.1 eval -c promptfooconfig.yaml      # needs the model
```

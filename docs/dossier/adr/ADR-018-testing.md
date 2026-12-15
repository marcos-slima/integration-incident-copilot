# ADR-018 — Testing: Real Graph with Substituted Edges, Real Services in CI, AI Quality Evaluated Separately

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-29, DA-38, DA-51, DA-53, DA-91, use-case validation 2026-10-07 (Block 5) | ADR-016, ADR-007, ADR-008 |

## Context

The nine original use-case documents showed code that did not exist and contradicted behaviour (e.g. "IDoc 51 matches no rule", when it does). Mock-heavy tests had passed while the real graph behaved differently. LLM outputs are probabilistic, so unit tests cannot assert answer quality.

## Decision

1. **Use-case tests run the compiled LangGraph**, replacing only Qdrant (returns a sample chunk) and the LLM (fixed answer). If the LLM must not be called, the substitute **fails** when called.
2. **Connectors are tested against recorded vendor responses** (cassettes) through `httpx.MockTransport`.
3. **Real services in CI** for what mocks cannot prove: Qdrant RAG quality (fastembed), Neo4j smoke, Postgres migrations and dashboard SQL, compose `/health`.
4. **AI quality is evaluated, not unit-tested:** promptfoo on the real pipeline (manual job), RAG IR metrics (CI), reranker significance (gate).
5. **Documentation claims are backed by tests**, and diagrams are tested against the code.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Real graph + substituted edges + CI services + separate AI evaluation | Chosen |
| B | Unit tests with mocks for every node | Previous state; missed real behaviour |
| C | Full E2E with live LLM in CI | Dossier analysis; needs GPU/credentials, flaky, costly |
| D | Snapshot testing of LLM outputs | Dossier analysis; brittle under model change |

## Evaluation Criteria

Fidelity to production behaviour · Determinism of CI · Cost · Ability to detect hallucination regressions · Speed.

## Selected Option

**A.**

## Rationale

- The bugs that mattered were integration bugs between nodes (state keys, ordering, guardrails); testing the real graph catches them deterministically.
- Fixed LLM answers test **the system's reaction** to model behaviour (invented source, high confidence on unknown id), which is what guardrails are for.
- Probabilistic quality needs statistical tools (pass rates, IR metrics, McNemar), not assertions.

## Trade-offs

| Gained | Given up |
|---|---|
| Deterministic, fast, realistic CI | LLM quality checked only on manual runs |
| Hallucination handling tested | Fixed LLM answers cannot test reasoning quality |
| Docs tied to tests | More test-infrastructure code (cassettes, loaders) |

## Consequences

- 1943 tests, coverage floor 80 % (84 % measured at R5, 2026-10-21).
- Markers separate service-dependent tests (`integration`, `rag_quality`, `neo4j_smoke`, `postgres_smoke`, `browser`).

## Risks

- No recorded load test results; no chaos tests; no mutation testing.
- Coverage concentration is now guarded: `packages/core/src/app/llm` 90 %, `packages/core/src/app/agent` 90 % and
  `packages/core/src/app/events` 85 %, with a CI per-module floor of 80 % (IIC-AUD-215).

## Evidence

- ✅ `tests/test_casos_de_uso.py`, `tests/cassette_loader.py`, `tests/cassettes/`, `tests/test_diagramas.py`
- ✅ `.github/workflows/tests.yml` (jobs `rag-quality`, `neo4j-smoke`, `compose-smoke`), `.github/workflows/quality.yml`
- 📏 Audit R5 (2026-10-21): 1943 tests, 84 % coverage

## Revisit Criteria

- Self-hosted GPU runner → nightly promptfoo with trend tracking.
- Pilot traffic → replay anonymised real incidents as an evaluation set.
- Guardrail logic changes frequently → add mutation testing on `nodes.py` guardrails and `escalation.py`.

# ADR-008 — RAG: Hybrid Retrieval, Cross-Encoder Rerank, Score-Based Admission, Top-1 Context

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-1, DA-17, DA-25, DA-29, DA-38, DA-42, DA-44, DA-45, DA-65 | ADR-007, ADR-009, ADR-012 |

## Context

Integration incidents mix **exact tokens** (IDoc status 51, HTTP 401, SAP basis error codes, transaction codes) with **semantic descriptions** in Portuguese and English. Early defects shaped the design:

- Blending several retrieved documents caused hallucinated combinations (DA-1).
- A score threshold applied **before** the reranker discarded good BM25 hits with moderate cosine, such as 0.47 (DA-25).
- Clamping the cross-encoder logits to [0,1] destroyed information (DA-42).
- A reference-fallback threshold justified by a non-existent corpus rejected 20/20 true queries (DA-44).

## Decision

1. **Hybrid search** on the curated tier: dense + BM25 sparse, server-side RRF fusion (prefetch 20 per leg).
2. **Floor tier** (`sap_reference_library`) consulted only when the curated tier is weak, with a **measured** threshold (0.665). It can be switched off for licensing reasons.
3. **Rerank all candidates** with a multilingual cross-encoder (`mmarco-mMiniLMv2-L12-H384-v1`), then **apply the sigmoid transformation**. Admission uses the reranker sigmoid when available; dense cosine is the fallback. Admission happens after reranking.
4. **Top-1** admitted chunk goes into the prompt; top-3 are kept as evidence.
5. **Graceful degradation**: Qdrant down → `[]`.
6. **Embedding identity** is part of the index contract (dimension/model guard).

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Hybrid + rerank + score-based post-rerank admission + top-1 | Chosen |
| B | Dense-only semantic search | Dossier analysis; weak on exact error codes |
| C | Top-k context (3–5 chunks) in the prompt | Rejected in DA-1 (context blending) |
| D | Threshold before the reranker | Rejected in DA-25 |
| E | Clamp rerank logits | Rejected in DA-42 |
| F | Fine-tuning instead of RAG | Dossier analysis, chapter 09 §9.5 |
| G | `bge-reranker-base` | DA-29 benchmark: equal quality, ~3.6× slower |

## Evaluation Criteria

Hit@1 / MRR@5 / nDCG@5 on the evaluation set · Exact-token recall · Multilingual fit · Latency on CPU · Traceability (citable sources) · Robustness to outages.

## Selected Option

**A.**

## Rationale

- BM25 catches error codes that embeddings blur; dense search catches paraphrases. RRF needs no score normalisation between them.
- Reranking *before* admission lets the strongest pairwise judge decide relevance; the sigmoid provides a bounded [0,1] score. Its midpoint does not establish a calibrated probability.
- Top-1 context trades recall for **attribution**: the cited source can be verified, which enables the cited-source guardrail (ADR-012).
- RAG over fine-tuning: knowledge freshness, citations and no labelled dataset requirement.

## Trade-offs

| Gained | Given up |
|---|---|
| Exact + semantic recall | Two models in memory (embedding + reranker), ~1.5 GiB per pod |
| Verifiable citations | Multi-document reasoning (top-1) |
| Calibrated, comparable scores | Calibration is generic sigmoid, not fitted on IIC data |

## Consequences

- Two-tier corpus gives two escalation thresholds (0.45 curated, 0.62 floor), both hypotheses until calibrated.
- CI evaluates retrieval on a real Qdrant with fastembed (no Ollama).
- The reranker is an **invariant**: changing it requires a DA plus a significance test (gate `reranker_invariant`, McNemar).

## Risks

- Saturated benchmark: at n=90 no reranker is significantly better than the baseline. The 15-document corpus no longer discriminates (TD-09).
- The 0.665 threshold is valid only for `nomic-embed-text`; Kyma uses fastembed (TD-08).

## Evidence

- ✅ `packages/core/src/app/rag/retriever.py::retrieve`, `packages/core/src/app/rag/retriever.py::_evidence_admission_score`, `packages/core/src/app/rag/retriever.py::_sigmoid_calibrate`, `packages/core/src/app/rag/retriever.py::rerank`
- ✅ `packages/core/src/app/rag/embedding_guard.py`, `packages/core/src/app/rag/index_manifest.py`
- 📏 `docs/RERANKER_BENCHMARK.md`, `data/eval/reranker_benchmark_results.json`; CI `rag-quality`; `data/eval/rag_eval_dataset.json` (110 items)
- ✅ `tests/test_retriever.py`, `tests/test_retriever_evidence_threshold.py`, `tests/test_da65_rag_degradation.py`

## Revisit Criteria

- Corpus grows beyond ~50 curated documents, or harder evaluation queries exist → re-benchmark rerankers and consider top-k with per-chunk attribution.
- Multi-hop incidents (cause spans systems) become common → graph-assisted retrieval (GraphRAG verified history, topology).
- Embedding backend unified across environments → re-measure thresholds once.

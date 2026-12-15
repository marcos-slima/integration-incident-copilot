# ADR-007 — AI Model: Local-First Open-Weight LLM behind a Provider-Agnostic Gateway, Selected on the Real Pipeline

| Status | Consolidates | Related |
|---|---|---|
| Accepted; canonical model `qwen3.6:35b-a3b` (DA-92) | DA-2, DA-4, DA-8, DA-10 (note), DA-12, DA-20, DA-45, DA-92 | ADR-008, ADR-012, ADR-013, ADR-021 |

## Context

The product exists for customers who cannot or will not adopt SAP AI Core. Many prohibit sending production integration data to public LLM endpoints; others already have OpenAI/Azure OpenAI contracts. The diagnosis must produce **valid structured output** and behave correctly **under uncertainty** (unknown identifiers, no matching document). Model families change every few months.

## Decision

1. **Local-first:** Ollama with an open-weight model as the default (`qwen3.6:35b-a3b`, MoE 35B / ~3B active, 128k context).
2. **Provider-agnostic:** OpenAI and Azure OpenAI (and any OpenAI-compatible origin) are available through the same `BaseChatModel` contract. The choice is configuration, governed by the sovereignty policy (ADR-013).
3. **Selection method:** candidates are compared with promptfoo on the **real pipeline** (connector + RAG + guardrails), including guardrail traps. **A reproducible failure on the critical case disqualifies a candidate, whatever its average.**
4. **Determinism:** `temperature=0` + `seed=42` where the origin supports a seed.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Local-first open-weight + agnostic gateway + real-pipeline selection | Chosen |
| B | Cloud-only frontier model (GPT/Claude/Gemini) | Excludes sovereignty-bound customers; kept as a governed option |
| C | SAP AI Core / Generative AI Hub only | Excludes the target segment (TCO doc) |
| D | `qwen2.5-coder:32b` (dense) | Chosen in DA-4; later superseded |
| E | `qwen3:30b-a3b` | Rejected in DA-4: linked a document when nothing matched |
| F | `qwen3-coder-next` (80B/3B MoE) | Canonical in DA-12 (10/10 tie); dropped for size (51 GB, OOM during evaluation) |
| G | Own provider interface instead of LangChain's `BaseChatModel` | Rejected (DA-10 note): reuse over reinvention |

## Evaluation Criteria

Behaviour on the critical cases (unknown identifier, IDoc 51 with RFC connector, wrong-cause traps) · Valid structured JSON · Fit in local memory next to the embedding and reranker models · Latency · Sovereignty · Swapability.

## Selected Option

**A**, with `qwen3.6:35b-a3b` passing 17/17 on 2026-10-13.

## Rationale

- The model choice is **an evidence-based, revisited decision**, not a preference. The same model (`qwen3.6:35b-a3b`) was **rejected** in DA-8 (invalid JSON 3/3 on the critical case) and **accepted** after the prompt and structured-output path evolved, passing 17/17. The history is kept in the log on purpose.
- The guardrails (ADR-012) make the system less sensitive to model choice, since a wrong source is discarded and confidence is capped. Model quality still determines how often an answer is useful.
- MoE with ~3B active parameters gives acceptable local latency on unified-memory hardware while leaving room for the reranker and the embedder.

## Trade-offs

| Gained | Given up |
|---|---|
| Sovereignty, zero marginal token cost locally | Lower raw capability than frontier models on hard cases |
| Vendor independence | The responsibility to re-evaluate when models change |
| Reproducible outputs per provider build | Determinism across providers/versions is not guaranteed |

## Consequences

- Prompt changes require a promptfoo re-baseline (ADR-012, gate `prompt_digest_measured`).
- Each deployment's model must be evaluated: the gate `deployed_model_evaluated` WARNs because Kyma uses `gpt-4o-mini` and has no baseline.
- `seed` capability handled per origin (`should_send_seed`, invariant 10).

## Risks

- 17 cases is a regression suite, not a statistically powered benchmark.
- The production cloud model (Kyma) quality is unmeasured.
- Local inference relies on one host (SPOF, ADR-020).

## Evidence

- 📏 `data/eval/promptfoo_baseline.json` (`qwen3.6:35b-a3b`, pass rate 1.0, 17 cases, 2026-10-13); `data/eval/promptfoo_qwen36_results.json`
- 📄 DA-4, DA-8, DA-12, DA-92 prose in `docs/DECISOES_DE_ARQUITETURA.md`
- ✅ `packages/core/src/app/config.py` (`llm_model`), `packages/core/src/app/llm/factory.py::get_chat_model`, `packages/core/src/app/llm/capabilities.py::should_send_seed`
- ✅ `promptfooconfig.yaml`, `tests/test_determinism_cross_provider.py`

## Revisit Criteria

- A new open-weight model family is released → run the same suite; adopt only on parity or better on the critical cases.
- Verified-accuracy data from a pilot shows a quality gap in a domain → evaluate a larger or cloud model for that domain via routing scores (ADR-021).
- Kyma evaluation shows the cloud model underperforms → change the Kyma ConfigMap model.

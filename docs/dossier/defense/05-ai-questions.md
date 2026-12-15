# Level 5 — AI Questions

## Q5.1 — Why this LLM?

**Short answer.** `qwen3.6:35b-a3b` is an open-weight MoE (35B total, ~3B active, 128k context). It passed 17/17 on my real-pipeline promptfoo suite (2026-10-13), and it fits in local memory next to the embedder and the reranker. The selection rule matters more than the model: candidates are compared on the full pipeline, not in isolation, and a reproducible failure on the critical case disqualifies a model regardless of its average.

**Deep answer: the history I'd tell.**
- `qwen3:30b-a3b` lost to `qwen2.5-coder:32b` because it linked a document when nothing matched (DA-4).
- `qwen3.6` was **rejected** once, failing the critical case 3/3 with invalid JSON (DA-8).
- `qwen3-coder-next` tied 10/10 but at 51 GB caused OOM (DA-12).
- After the prompt and structured-output path evolved, `qwen3.6` passed 17/17 and became canonical (DA-92).

The model decision is revisited with the same method, not fixed forever.

**Trade-offs.** Less raw capability than frontier models; 17 cases is a regression suite, not a powered benchmark. The cloud model used in Kyma (`gpt-4o-mini`/Azure) is **not yet evaluated**, and a gate warns about it.

**Evidence.** `data/eval/promptfoo_baseline.json`; ADR-007.

---

## Q5.2 — Why RAG?

**Short answer.** Three reasons:
1. **Freshness:** edit a playbook, re-ingest, done.
2. **Traceability:** the answer cites a retrievable source, and I *verify* that the cited source was actually retrieved.
3. **Data reality:** 15 curated playbooks are enough for RAG and nowhere near enough for training.

**Deep answer: the RAG design.**
- Hybrid dense + BM25, because error codes like "IDoc status 51" need exact tokens.
- A multilingual cross-encoder reranks **all** candidates.
- After reranking, admission uses the reranker sigmoid when available and dense cosine otherwise.
- Top-1 chunk to the prompt.
- Reference-library fallback at a measured threshold.

Each of those is the fix for a real defect: context blending, a threshold applied before the reranker, clamped logits, and a threshold justified by a corpus that never existed.

**Evidence.** ADR-008; `packages/core/src/app/rag/retriever.py`.

---

## Q5.3 — Why not fine-tuning?

**Short answer.** There's no labelled dataset of incident → verified diagnosis yet, fine-tuned knowledge can't be cited or verified, and every base-model change would mean retraining. Fine-tuning becomes useful **later**, for format and style adherence of a small local model, trained on verified diagnoses (`diagnosis_correct=true`). It would complement RAG, not replace it.

**Evidence.** ch. 09 §9.5.

---

## Q5.4 — How do you mitigate hallucinations?

**Short answer.** In layers, all in code:
1. Rules answer known errors without an LLM.
2. Weak evidence goes to a human **before** the LLM is called.
3. Top-1 context avoids blending.
4. Confidence is capped by evidence (`≤ evidence + 0.25`; 0.4 on fallback data; 0.3 with no context).
5. A cited source that wasn't retrieved is nulled, confidence drops to 0.3, and escalation is marked `abstained`.
6. Two confidences are returned: what the model said, and what the pipeline computed.

**Evidence.** `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada`; promptfoo guardrail traps; ch. 09 §9.7.

**Follow-ups.** "Can it still hallucinate?" → yes, inside a grounded document, e.g. a wrong step from the right playbook. That's why answers are recommendations with sources, and why there's a verification loop.

---

## Q5.5 — How do you validate AI responses?

**Short answer.** Structurally: a Pydantic schema for the structured output, plus a fallback chain if parsing fails. Semantically, with deterministic checks: the cited source must be in the retrieved set, and confidence is bounded. Operationally: an escalation signal from observable facts, human review, and `/verify` to record whether the diagnosis was correct. Offline: promptfoo on the real pipeline and IR metrics on retrieval.

**Evidence.** `packages/core/src/app/agent/state.py::DiagnosisModel`; `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails`; DA-28/50.

---

## Q5.6 — What happens when the AI is wrong?

**Short answer.** Usually the system has already signalled low confidence, because confidence follows evidence. Nothing is executed automatically; the analyst sees the sources and trust levels, and the AI warning is mandatory. When the analyst verifies, `diagnosis_correct=false` and the real root cause are recorded, which feeds the accuracy KPI and, with GraphRAG, future prompts as **verified** fact.

---

## Q5.7 — How do you prevent prompt injection?

**Short answer.** Defence in depth:
- Every untrusted input (description, logs, payload, connector data, RAG chunks, web results) is normalised, injection patterns are neutralised, invisible characters stripped, PII redacted, and the block is delimited as data.
- The **structural** defence is stronger: the LLM has no write tools, connectors are called by code rather than by the model, and the only model-callable tool is a policy-gated web search.

A successful injection can at worst produce a bad recommendation, which the guardrails then cap.

**Evidence.** `packages/core/src/app/agent/nodes.py::sanitize_untrusted_input`; `tests/test_prompt_injection.py`, `tests/test_web_search_injection.py`; ADR-011.

**Follow-ups.** "Pattern lists are incomplete." → agreed; that's why the read-only design is the real control.

---

## Q5.8 — What happens if the LLM is unavailable?

**Short answer.** Transport failures open the provider's circuit, back off, and try the next **eligible** provider. Eligibility is decided by data sensitivity and the provider's real origin, so confidential data never falls back to a non-allowlisted cloud; the request fails explicitly instead. Rules keep answering known errors; non-retryable failures (context limit, budget) stop immediately.

**Evidence.** `tests/test_llm_gateway.py`; ADR-020; DA-68.

---

## Q5.9 — Which part is deterministic, which is probabilistic?

**Short answer.** Probabilistic: the narrative (root cause, steps, cited source) and, if enabled, the decision to use web search. Deterministic: everything else, including validation, sensitivity, routing, connectors, retrieval, rules, escalation, provider selection, guardrails, evidence and persistence. Retrieval uses models, but without sampling, so it's reproducible.

**Evidence.** ch. 09 §9.1.

---

## Q5.10 — Why an agent? Why ReAct?

**Short answer.** Agency is confined to one decision: whether external context from an approved web source is needed to explain an unfamiliar error. That's bounded at 8 steps with one tool. Without an approved source, the node becomes a single structured LLM call. Routing is deliberately **not** agentic, because code makes that decision better.

**Evidence.** ADR-010; `packages/core/src/app/agent/nodes.py::_web_search_allowed`.

---

## Q5.11 — How do you evaluate the AI over time?

**Short answer.**
- Prompt digest gating: any prompt change forces a re-evaluation.
- promptfoo baseline per model.
- RAG IR metrics in CI on a real Qdrant.
- A statistical invariant on the reranker (McNemar). It showed at n=90 that no candidate is significantly better, which tells me the benchmark corpus is too easy and is next to improve.
- Online, the verification loop and Langfuse scores.

**Evidence.** gates `prompt_digest_measured`, `reranker_invariant`, `deployed_model_evaluated`; ADR-018.

# ADR-012 — Prompt Strategy: Versioned Prompt Artefact, Persona Template, Structured Output, Guardrails in Code

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-1, DA-3, DA-15/16, DA-25, DA-53, DA-71, DA-74, DA-76, DA-83 | ADR-007, ADR-008, ADR-010 |

## Context

Several lessons came from real failures:

- Instructions in the prompt did not reliably stop the model from overstating confidence or citing documents it never received (DA-3).
- `Field(description=...)` metadata did not influence Ollama's structured output, while explicit prompt instructions did.
- Prompt text was edited without re-evaluation, so a "measured" quality claim silently stopped being true (DA-53).
- Answers had to come back in the user's language (DA-74).

## Decision

1. The prompt is a **versioned artefact** (`PromptSpec`: version + SHA digest over template, slots, schema fingerprint and locale). Provenance (`llm_model`, `prompt_version`, `prompt_digest`) is returned and persisted. A gate fails if the digest differs from the measured baseline.
2. **One template + three personas.** The output language comes from a per-locale instruction.
3. **Structured output** (`DiagnosisModel`) via `response_format`, with field descriptions written deliberately because they are the model's only semantic guidance.
4. **Context engineering:** top-1 chunk, connector facts, smart log truncation, and untrusted blocks sanitised and delimited.
5. **Guardrails live in code, not in the prompt:** evidence ceiling, fallback cap, no-context cap, cited-source verification.
6. When the rule engine answers, `prompt_version` and `prompt_digest` are **NULL**, because no prompt produced the answer (invariant 21).

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Versioned prompt + persona template + structured output + code guardrails | Chosen |
| B | Prompt-only guardrails ("only cite retrieved documents", "be conservative") | Rejected in DA-3 |
| C | Free-text output parsed by regex | Kept only as a fallback chain |
| D | Prompt management in an external tool (e.g. Langfuse prompts) without digest gating | Dossier analysis |
| E | Few-shot examples per domain | Dossier analysis; not adopted (context cost, top-1 strategy) |

## Evaluation Criteria

Reliability of constraints · Detectability of changes · Reproducibility · Token cost · Language support · Auditability per answer.

## Selected Option

**A.**

## Rationale

- A constraint that must hold every time belongs in code, where it can be tested. The prompt only asks for the best explanation.
- A digest-gated prompt turns "we measured this prompt" from a claim into an invariant.
- Structured output makes downstream guardrails possible (typed fields) and validates confidence ranges at the source.

## Trade-offs

| Gained | Given up |
|---|---|
| Guarantees independent of model obedience | Some answers are capped even when the model was right |
| Change detection | Every prompt edit costs a promptfoo run |
| Typed, parseable output | Models with weak JSON adherence are disqualified (DA-8 history) |

## Consequences

- The fallback chain for structured output (schema → schema-less → regex → `_fallback_diagnosis`) guarantees an answer.
- `ai_warning` and the XAI `explanation` are part of the response contract (DA-76/83).
- The prompt baseline file stores per-locale digests.

## Risks

- Guardrail thresholds (`+0.25` margin, 0.4, 0.3) are policy choices, not learned values.
- Delimiting untrusted content reduces injection risk but cannot eliminate it.

## Evidence

- ✅ `packages/core/src/app/agent/prompts.py::PromptSpec`, `packages/core/src/app/agent/prompts.py::compute_digest`, `packages/core/src/app/agent/prompts.py::persona_for`
- ✅ `packages/core/src/app/agent/state.py::DiagnosisModel`, `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails`, `packages/core/src/app/agent/nodes.py::_fallback_diagnosis`
- ✅ `data/eval/prompt_baseline.json`; gate `prompt_digest_measured`
- ✅ `tests/test_prompt_versioning.py`, `tests/test_nodes_structured_output.py`, `tests/test_evidence.py`

## Revisit Criteria

- Verified accuracy shows caps are too strict or too lax → recalibrate thresholds from data.
- Providers with prompt caching are used at scale → reorder the template to maximise the cacheable prefix.
- Domain-specific failure patterns emerge → evaluate few-shot examples per persona under the same digest discipline.

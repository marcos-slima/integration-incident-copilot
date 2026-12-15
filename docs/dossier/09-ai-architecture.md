# 09 — AI / Copilot / Agent Architecture

> **Review note.** The retriever uses the reranker sigmoid for admission when available, with dense cosine as fallback. The separate reference lookup trigger still examines dense scores in the curated tier; sigmoid scores do not calibrate diagnostic correctness. GraphRAG, ontology enrichment and checkpointing are independent opt-in capabilities. [Retriever](../../packages/core/src/app/rag/retriever.py) · [Graph](../../packages/core/src/app/agent/graph.py).

> **Thesis.** In IIC the LLM is a **bounded component inside a deterministic system**. It writes the explanation; code decides routing, rule matching, admissible evidence, how confident the answer may be, whether to escalate, and where data may go.

## 9.1 Deterministic vs probabilistic map

| Stage | Nature | Decided by | Evidence |
|---|---|---|---|
| Input validation, sensitivity classification | Deterministic | Pydantic limits, `classify_sensitivity` (client can only **raise** sensitivity) | ✅ `packages/core/src/app/llm/gateway.py::classify_sensitivity` |
| Domain routing | Deterministic | `classify_domain` over the YAML skill index | ✅ invariant 6 |
| Fact gathering | Deterministic | Connector `fetch()` | ✅ `packages/core/src/app/connectors/` |
| Retrieval | Deterministic, model-based (fixed embeddings and reranker, no sampling) | Hybrid search + cross-encoder + score-based admission | ✅ `packages/core/src/app/rag/retriever.py` |
| Known-error diagnosis | Deterministic | Rule engine (28 rules) | ✅ `packages/core/src/app/agent/rules.py` |
| Escalation / HITL gate | Deterministic | `compute_escalation_signal` (reason codes) | ✅ `packages/core/src/app/agent/escalation.py` |
| Provider selection | Deterministic | Policy engine: eligibility → scoring | ✅ `packages/core/src/app/llm/routing.py::evaluate_routing` |
| **Root-cause narrative, next steps, cited source** | **Probabilistic** | LLM (ReAct, structured output) | `packages/core/src/app/agent/nodes.py::_run_diagnosis_agent` |
| **Web search decision** (if enabled) | **Probabilistic** | LLM tool call, inside a fail-closed policy | `packages/core/src/app/agent/nodes.py::_web_search_allowed` |
| Confidence bounding, source check | Deterministic | Guardrails | ✅ `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails` |
| Evidence list, trust levels | Deterministic | `_assemble_evidence` (never LLM self-assessment) | ✅ invariant 4 |

## 9.2 End-to-end AI flow inside a specialist node

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    ST["state<br/>connector + hits"] --> RE{"rule<br/>match?"}
    RE -->|yes| RD["rule diagnosis<br/>no prompt"]
    RE -->|no| ES{"escalation<br/>pre-check"}
    ES -->|weak evidence| HL["HITL<br/>interrupt / pending"]
    ES -->|ok| PB["build prompt<br/>persona · top-1 chunk<br/>sanitised · redacted"]
    PB --> GW["AI Gateway<br/>policy · budget · CB"]
    GW --> RA["ReAct agent<br/>≤ 8 steps<br/>web tool if allowed"]
    RA --> SO{"structured<br/>output ok?"}
    SO -->|no| FB["retry w/o schema<br/>→ regex JSON<br/>→ fallback"]
    SO -->|yes| GR["guardrails<br/>caps · cited source"]
    FB --> GR
    RD --> EV["evidence<br/>+ confidences"]
    GR --> EV
    HL --> EV
    classDef d fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef p fill:#f3eefb,stroke:#7a5ba6,color:#1a1a1a
    classDef h fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class ST,RE,RD,ES,PB,GW,SO,GR,EV d
    class RA,FB p
    class HL h
```

## 9.3 Models

| Role | Model | Where it runs | Why this model | Evidence |
|---|---|---|---|---|
| Diagnosis LLM (canonical, local) | `qwen3.6:35b-a3b` (MoE, 35B total / ~3B active, 128k context) | Ollama on the host (GMKtec EVO-X2, 128 GB unified RAM) | 17/17 on the real-pipeline promptfoo suite (2026-10-13); fits in memory next to the embedding and reranker models. The previous canonical, `qwen3-coder-next` (51 GB), tied on quality but caused OOM during evaluation | 📏 `data/eval/promptfoo_baseline.json`; DA-92, DA-12 |
| Diagnosis LLM (Kyma profile) | `gpt-4o-mini` primary, Azure OpenAI fallback | Cloud, under sovereignty policy | Managed capacity in the BTP deployment | `deploy/kyma/configmap.yaml`; ⚠️ **not evaluated**: gate `deployed_model_evaluated` WARNs |
| Embeddings (local) | `nomic-embed-text` (768-d) | Ollama | Local, multilingual enough for PT/EN technical text | `packages/core/src/app/config.py` |
| Embeddings (CI / Kyma) | `BAAI/bge-small-en-v1.5` (384-d) via fastembed | In-process | No Ollama in CI or Kyma | DA-38 |
| Sparse | `Qdrant/bm25` | In-process | Exact tokens: error codes, transactions, status numbers | `packages/core/src/app/rag/retriever.py` (`SPARSE_MODEL_NAME`) |
| Reranker | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | In-process CPU | Multilingual (queries are mostly Portuguese; the old `ms-marco` baseline is English-only). DA-29 (13 cases): Hit@1 0.85→0.92 over the baseline. **Re-run 2026-10-18 on 90 queries:** Hit@1 0.978 vs baseline 0.967 vs `bge-reranker-base` 0.989, with **no difference statistically significant** (McNemar p ≥ 0.625) because the 15-document corpus sits near the ceiling. Kept for multilingual fit and latency (2.0 s vs 7.4 s for bge on a full-corpus rerank) | 📏 `docs/RERANKER_BENCHMARK.md`, `data/eval/reranker_benchmark_results.json`, gate `reranker_invariant`; DA-29, invariant 1 |

**Model selection method.** Models are compared on the **real pipeline** (connector + RAG + guardrails), not in isolation. Reproducible failure on the critical case disqualifies a candidate regardless of its average score. That rule removed `qwen3:30b-a3b` (DA-4) and, in an earlier round, `qwen3.6:35b-a3b` itself, which failed the critical case 3/3 with invalid JSON (DA-8). The re-evaluation on 2026-10-13 passed it 17/17 after the prompt and structured-output path had evolved. The decision log keeps the full history on purpose: model choice is revisited with the same method, not fixed forever.

**Determinism.** `temperature=0.0` plus `seed=42`. Temperature alone is not deterministic on Ollama (DA-2). The seed is sent only to origins that accept it (`packages/core/src/app/llm/capabilities.py::should_send_seed`, invariant 10).

## 9.4 Prompting and context engineering

| Element | Implementation | Why |
|---|---|---|
| **Template + persona** | `DIAGNOSIS_TEMPLATE` with `{persona}`; personas `SAP_SPECIALIST_PERSONA`, `ENTERPRISE_SPECIALIST_PERSONA`, `GENERIC_INTEGRATION_PERSONA` chosen by `persona_for(agent_domain)` | Domain expertise without separate prompts to maintain |
| **Versioned prompt** | `PromptSpec` (version `1.0.0` + SHA digest over template, slots, schema fingerprint, locale); provenance in the response and DB | Any text change is detected; gate `prompt_digest_measured` forces a promptfoo re-baseline (DA-53, invariant 20) |
| **Output language** | `OUTPUT_LANGUAGE_INSTRUCTIONS` by `locale` (pt-BR default, en) | DA-74 |
| **Structured output** | `DiagnosisModel` (Pydantic) via `response_format`. Field descriptions are deliberate: they are the only semantic guidance the model receives through tool-calling | `packages/core/src/app/agent/state.py::DiagnosisModel` |
| **Top-1 context** | Only the best admitted chunk goes into the prompt | Prevents blending of contradictory playbooks (DA-1) |
| **Connector facts first-class** | The connector message is included and also joins the rule-engine text | Facts beat recollection |
| **Smart truncation** | Exception lines (`Caused by`, `HTTP 4xx/5xx`, `MAPPING_FAIL`, `SAP Fault`…) kept before truncating logs | `packages/core/src/app/agent/nodes.py::_smart_truncate` |
| **Untrusted blocks** | RAG chunks, connector data, web results sanitised, redacted, size-limited and delimited as *data, not instructions* | DA-71 |
| **Graph history** (opt-in) | Three trust labels in the prompt: *VERIFIED* > *confirmed automatically* > *UNCONFIRMED HYPOTHESIS* | `packages/core/src/app/rag/graph_store.py::format_graph_context_for_prompt`; DA-28 |

## 9.5 RAG design

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    Q["query =<br/>description +<br/>connector msg"] --> DN["dense<br/>embedding"]
    Q --> SP["sparse<br/>BM25"]
    DN --> RRF["RRF fusion<br/>prefetch 20/leg<br/>curated tier"]
    SP --> RRF
    RRF --> W{"curated<br/>strong?"}
    W -->|no| RL["reference library<br/>dense · 0.665"]
    W -->|yes| POOL["candidate pool"]
    RL --> POOL
    POOL --> CE["cross-encoder<br/>rerank all"]
    CE --> SG["sigmoid<br/>transformation"]
    SG --> AD["admission<br/>reranker sigmoid; cosine fallback"]
    AD --> TOP["top-3 hits<br/>top-1 to prompt"]
    classDef r fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef g fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    class Q,DN,SP,RRF,RL,POOL,CE,SG,TOP r
    class W,AD g
```

Key engineering decisions, each a fix of a real defect:

1. **Threshold after the reranker, not before** (DA-25). Previously a document with strong BM25 but moderate cosine (e.g. 0.47) never reached the cross-encoder.
2. **Sigmoid transformation** of cross-encoder logits (DA-42). Clamping to [0,1] threw away all negative-score information. The raw logit is kept for audit; the transformed score is used for admission. This does not establish statistical calibration.
3. **Two-tier corpus.** A curated tier (playbooks written for incidents) and a floor tier (generic manuals) carry different evidential weight, so escalation uses separate thresholds per tier (DA-44).
4. **Reference fallback threshold measured, not guessed.** 0.665 sits between the measured true-query minimum (0.672) and false-query maximum (0.658). The old value of 0.85, justified by a corpus that never existed, rejected 20/20 true queries. Valid only for `nomic-embed-text` ⚠️.
5. **Graceful degradation.** Qdrant down → `[]` → rules still answer (DA-65).

**Why RAG, and why not fine-tuning**

| Criterion | RAG (chosen) | Fine-tuning |
|---|---|---|
| Knowledge freshness | Edit a playbook, re-ingest (idempotent) | Retrain per change |
| Traceability | Every answer cites a retrievable source, verified by the guardrail | Knowledge is opaque inside the weights; cannot cite |
| Data volume | Works with 15 curated playbooks | Needs thousands of labelled incident/diagnosis pairs that do not exist |
| Sovereignty and cost | Base models swappable; no training infrastructure | GPU training, re-done for every base-model change |
| Hallucination control | Abstention when the cited source was not retrieved | No structural check possible |

Fine-tuning would make sense **later** for *style and format adherence* of a small local model, using verified diagnoses (`diagnosis_correct=true`) as training data. It would complement RAG, not replace it.

## 9.6 Agents, tools and orchestration

| Aspect | Design | Why |
|---|---|---|
| Topology | **Supervisor + 3 specialists** (sap, saas, generic), routed by code | Multi-agent where it adds value (domain expertise), deterministic where it must be auditable (routing) — DA-22 |
| Specialist internals | `create_react_agent` with `response_format=DiagnosisModel` and `recursion_limit=8` | Bounded autonomy: the LLM may decide to search, but cannot loop indefinitely |
| Tools inside the graph | Only `web_search_tool`, and only when `_web_search_allowed` (switch + policy + approved source per `interface_type`) | Least capability; web egress is a data-leak vector |
| Tools exposed outward | MCP `diagnose_incident`, `list_connectors`, read-only, enforced by `enforce()` against YAML capability contracts | Fail-closed capability registry ready for future write tools (DA-27/63) |
| Agent-to-agent | A2A 0.3 server (`message/send`, `tasks/get`), agent card | IIC as a specialist callee for orchestrator agents (DA-14) |
| Memory | No conversational memory. Request state lives in `CopilotState`; durable state via checkpoints (opt-in); long-term operational memory via GraphRAG verified causes (opt-in) | A diagnosis is a transaction, not a chat. Long-term memory must hold **verified** facts only |
| Human-in-the-loop | Escalation pre-check **before** the LLM call; `interrupt()` with `PostgresSaver`; resume via `POST /incidents/{id}/review` (approve / edit / reject) | No paid inference on cases the evidence cannot support; human accountability (DA-75) |

**Why an agent at all, and not a fixed workflow?** The outer workflow *is* fixed: that is the LangGraph graph. Agency is confined to the one step where it pays off, deciding whether external context (approved web sources) is needed to explain an unfamiliar error. Remove that tool and the node becomes a single structured LLM call, which is exactly what happens when no approved source exists.

## 9.7 Guardrails and hallucination mitigation

| # | Guardrail | Mechanism | Evidence |
|---|---|---|---|
| G1 | Rules before LLM | Known errors never reach the model | DA-33 |
| G2 | Evidence ceiling | `model_confidence ≤ evidence_strength + 0.25` | `EVIDENCE_CONFIDENCE_MARGIN` |
| G3 | Fallback-data cap | Unrecognised identifier → cap 0.4 + visible prefix | `tests/test_casos_de_uso.py::test_uc02_identificador_desconhecido_limita_a_confianca` |
| G4 | No-context cap | No document, connector or rule → cap 0.3, `matched_source=None` | UC-03 |
| G5 | Cited-source verification | LLM cites a source not retrieved → nulled, cap 0.3, `abstained` | `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada` |
| G6 | Two confidences | `model_confidence` (what the model said, capped) vs `diagnosis_confidence = evidence_strength × model_confidence` (computed) | `packages/core/src/app/models/models.py::DiagnosisResponse` |
| G7 | Escalation reasons | `grounded`, `no_context`, `abstained`, `floor_tier_weak`, `curated_tier_weak` | `packages/core/src/app/agent/escalation.py::Reason` |
| G8 | HITL gate | Weak evidence → human, not LLM | DA-75 |
| G9 | Structured-output fallback chain | Schema → schema-less retry → regex JSON → `_fallback_diagnosis` | `packages/core/src/app/agent/nodes.py::_fallback_diagnosis` |
| G10 | AI disclosure | Mandatory `ai_warning`; XAI `explanation` with highlighted chunks | DA-76/83 |

Confidence values are **heuristics, not calibrated probabilities**, and the documentation says so. `evidence_strength` is a heuristic derived from available evidence. The escalation thresholds (0.45 curated, 0.62 floor) are explicit starting hypotheses awaiting calibration on the full corpus. ⚠️

## 9.8 AI security

| Threat | Controls | Residual risk |
|---|---|---|
| **Prompt injection** (direct or indirect via logs, payloads, RAG chunks, connector data, web) | `sanitize_untrusted_input`: Unicode normalisation in two passes, pattern neutralisation (`[CONTEUDO_REMOVIDO_INJECTION]`), invisible-character removal, PII redaction; untrusted blocks delimited; no write tools; capability registry fail-closed | Pattern-based defence is not complete; impact is limited by read-only tools and guardrails |
| **Data leakage to providers** | Confidential by default; real connector data ⇒ confidential; egress decided on the provider's real origin; `strict` vs `cloud_with_dlp`; `PolicyViolationError` instead of silent fallback | `cloud_with_dlp` relies on regex redaction quality; NER (DA-80) is not yet in the data path (IIC-AUD-206) |
| **Leakage through telemetry** | Langfuse `mask=redact_pii_deep`; redacting checkpointer; redacted `incidents.description`; CloudEvents payload never logged | — |
| **Leakage through web search** | Off by default; `approved` sites per interface; `public_only` blocks when confidential data is present; query sanitised | Approved-site list governance |
| **Tool abuse** | MCP tools read-only; `enforce()` denies unregistered tools; risk level, scopes, approval flag per skill | Scopes are not yet granular per API key |
| **Cost abuse** | Per-diagnosis budget (USD 1.00 default, 25 % reserve), rate limits, admission control | — |

## 9.9 Availability of the AI layer

| Situation | Behaviour |
|---|---|
| LLM provider unreachable | Typed failure → circuit opens (3 failures / 30 s) → backoff → next **eligible** provider (DA-20/68) |
| No eligible provider for the data's sensitivity | `PolicyViolationError`, explicit error to the caller; nothing is sent |
| Context too large / output limit / budget exhausted / validation error | Non-retryable classes: stop and report, no blind retries (DA-68) |
| LLM returns unparseable output | Fallback chain (G9); the response is still produced, with low confidence |
| Known error while the LLM is down | Rule engine answers normally |
| Qdrant down | Rules + connector facts; the LLM gets no chunk, so caps apply |

## 9.10 AI evaluation

| Layer | Method | Data | Where it runs | Status |
|---|---|---|---|---|
| End-to-end diagnosis quality | promptfoo on the real pipeline (17 cases, including guardrail cases: unknown identifier, wrong-cause traps) | `promptfooconfig.yaml`, `data/eval/promptfoo_baseline.json` | Manual (needs a model); CI job is `workflow_dispatch` | 📏 17/17 for `qwen3.6:35b-a3b` (2026-10-13); Kyma model not evaluated ⚠️ |
| Retrieval quality | Hit@1 / Recall@5 / MRR@5 / nDCG@5 | `data/eval/rag_eval_dataset.json` (110 items) | CI job `rag-quality` against real Qdrant with fastembed | ✅ CI |
| Reranker selection | 4-model benchmark on the full corpus, then a statistical invariant check (McNemar + 95 % CI) on every gate run | 13 in-scope cases at decision time; 90 on 2026-10-18 | `scripts/benchmark_rerankers.py`, gate `reranker_invariant` | 📏 At n=90 no candidate is significantly better; the benchmark no longer discriminates. ⚠️ Needs a harder corpus |
| Pipeline behaviour | Use-case tests with stubbed Qdrant and LLM; the stub fails if called when it must not be | `tests/test_casos_de_uso.py` | CI | ✅ |
| Guardrails / evidence | Unit tests on caps, abstention, evidence | `tests/test_evidence.py`, `tests/test_escalation.py` | CI | ✅ |
| Injection / web safety | Injection and web-search guardrail tests | `tests/test_web_search_injection.py`, `tests/test_web_search_tool_guardrails.py` | CI | ✅ |
| Online feedback | `/incidents/{id}/verify` → `diagnosis_correct`; Langfuse scores | Production | — | ⚠️ No production data yet |

## 9.11 Inference cost

| Lever | Implementation |
|---|---|
| Avoid the call | Rule engine; HITL pre-check skips LLM calls on weak evidence |
| Cheap model by default | Local Ollama: zero marginal token cost (hardware amortised; see the TCO document) |
| Small prompt | Top-1 chunk, smart truncation |
| Budget before the call | Token estimate (`cl100k_base`, fallback `len//4`) × registry price, checked before invocation; per-diagnosis budget (DA-67) |
| Real metering after the call | `usage_metadata` persisted (`llm_usage`, `llm_budget_ledger` with deviation ratio) (DA-48) |
| Cost-aware routing | Scoring phase of the policy engine weighs cost and latency **after** hard constraints (DA-66/72) |

## 9.12 The questions an AI architect will ask

| Question | Short answer |
|---|---|
| Why use AI at all? | Integration incidents arrive as free text with logs. Known patterns are handled by rules; the long tail needs language understanding to connect symptoms, facts and playbooks |
| Why not a deterministic solution? | It is deterministic wherever possible (routing, rules, evidence, escalation, policy). AI covers only what rules cannot enumerate |
| Why RAG? | Freshness, citations and the ability to *verify* the cited source; see 9.5 |
| Why not fine-tuning? | No labelled dataset, no traceability, retraining cost; a possible complement later, see 9.5 |
| Why this model? | Best real-pipeline result that fits local hardware next to the embedder and reranker; method in 9.3 |
| How does the model receive context? | Persona + incident + connector facts + top-1 admitted chunk (+ verified graph history), all sanitised and redacted |
| How is the answer validated? | Structured schema; cited-source check; evidence-bounded confidence; escalation signal; human review on weak evidence |
| What happens when the AI is wrong? | Confidence is capped by evidence, so a wrong answer is usually low-confidence. Weak cases go to a human; verification records correctness; nothing is executed automatically |
| What happens when the model is unavailable? | Policy-respecting failover; explicit error if nothing eligible exists; rules keep working |
| Which part is deterministic? | Everything except the narrative and the web-search decision; see 9.1 |

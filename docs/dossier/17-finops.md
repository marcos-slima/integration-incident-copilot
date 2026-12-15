# 17 — FinOps / Cost Architecture

## 17.1 Cost model

🧮 **Cost per incident** = infrastructure share + LLM cost + external API cost

- **Infrastructure share** = (pods × pod cost + Qdrant + Redis + Postgres + observability) ÷ incidents per period
- **LLM cost** = P(LLM path) × Σ over calls (tokens_in × price_in + tokens_out × price_out)
  - P(LLM path) = 1 − P(rule hit) − P(HITL pre-check)
  - calls per diagnosis ≥ 1 (ReAct steps, schema-less retry, failover)
- **External APIs** = connector calls (usually inside existing licences) + web search (free endpoint)

The design attacks the dominant variable term, **P(LLM path) × tokens × price**, on every factor.

## 17.2 Cost components

| Component | Driver | Current design | Evidence |
|---|---|---|---|
| Compute (API) | Replicas × 0.25–1 vCPU, 1.5–2 GiB | HPA 2–6 | `deploy/kyma/` |
| Compute (worker) | 1 replica, same size | Fixed | `deploy/kyma/worker.yaml` |
| Storage / DB | Incidents (unbounded ⚠️), registry, usage | Postgres optional | ch. 08 |
| Vector DB | Corpus size, replicas | Qdrant single instance | ch. 08 |
| Network | LLM egress, connector calls | Small payloads, top-1 chunk | — |
| Observability | Traces volume, metrics cardinality | Langfuse optional; metrics bounded by provider/model/domain labels | `packages/core/src/app/metrics.py` |
| **LLM inference** | Calls × tokens × price | Local by default (zero marginal token cost); cloud under policy | DA-20/26 |
| Embeddings | Ingestion volume | Local (Ollama/fastembed), one-off per corpus change | `packages/core/src/app/rag/ingest.py` |
| Third-party services | Resend (e-mail), DuckDuckGo | Minimal | DA-55, DA-57 |

## 17.3 Controls already implemented

| Control | Mechanism | Evidence |
|---|---|---|
| **Avoid the call** | Rule engine (zero-token answers); HITL pre-check before any paid call on weak evidence | DA-33, DA-75 |
| **Small prompts** | Top-1 chunk; smart log truncation keeping exception lines | DA-1, DA-30 |
| **Budget before the call** | Per-diagnosis budget (`diagnosis_budget_usd` = 1.00, reserve 25 %); token estimate with `cl100k_base` (fallback `len//4`) × price; candidate ineligible if it does not fit | `packages/core/src/app/llm/budget.py`; DA-67 |
| **Real metering after the call** | Provider `usage_metadata` persisted; ledger with estimated vs actual cost and deviation ratio | `llm_usage`, `llm_budget_ledger`; DA-48 |
| **Cost-aware routing** | Policy engine scores eligible candidates on cost and latency **after** hard constraints | `packages/core/src/app/llm/routing.py`; DA-66/72 |
| **Monthly limits per model** | `llm_models.monthly_limit_tokens`; prices `price_in_per_1m` / `price_out_per_1m` from the registry | `packages/core/src/app/admin/models.py` |
| **Visibility** | `iic_llm_cost_usd_total`, `iic_llm_tokens_total`, `iic_llm_budget_deviation_ratio`; `incidents.cost_usd`; `/admin/metrics/domains` | DA-70/87 |
| **CPU-only image** | Torch CPU wheel removes ~4.5 GB of CUDA libraries from every image and pod | `pyproject.toml` |

⚠️ **Price defaults.** Without registry prices, the code uses a flat internal estimate of USD 0.01 per 1K tokens for `openai`/`azure_openai` (`packages/core/src/app/llm/gateway.py`, `packages/core/src/app/llm/routing.py`). For a small model such as `gpt-4o-mini` this overestimates cost by a large factor, which can make the budget reject candidates that are in fact cheap. Production must load real prices into the registry.

## 17.4 Local vs cloud vs SAP AI Core

The earlier comparison was removed because its commercial assumptions were
not validated. There is no verified price comparison or break-even threshold
in this dossier. Evaluate hardware amortisation, energy, operations, provider
prices and contract-specific services against a representative workload.
The illustrative calculations below are scenarios, not quotations.

## 17.5 Illustrative cost per incident 🧮

Assumptions: 1,000 incidents/day; 50 % LLM path; ~3k tokens per LLM diagnosis (2.4k in / 0.6k out); 2 API pods + 1 worker. Prices are **parameters**, to be taken from the provider's current price list.

| Scenario | LLM cost/day | Infra (order) | Cost per incident |
|---|---|---|---|
| Local model | ≈ 0 | Amortised hardware + energy + K8s | Dominated by infrastructure |
| Cloud small model at P_in / P_out per 1M tokens | 500 × (2,400 × P_in + 600 × P_out) / 10⁶ | K8s only | LLM share = that ÷ 1,000 |
| Same, but rule + HITL share drops from 50 % to 20 % | × 1.6 (800 instead of 500 LLM diagnoses) | — | Shows what the deterministic path is worth |

The model makes the main point quantitatively. Each percentage point of rule-engine deflection and HITL pre-check removes LLM cost linearly. Model price matters less than **how often the model is called**.

## 17.6 FinOps backlog

1. Load real provider prices into the registry; remove or flag the flat USD 0.01/1K default.
2. Retention on `incidents`/usage tables (storage growth is unbounded today).
3. Add a monthly cost dashboard (Grafana) from `llm_usage` with budget burn-down.
4. Measure P(rule hit) and P(HITL) in a pilot; recalculate the break-even with real token counts.
5. Prompt caching for providers that support it (the persona and template prefix is stable and versioned).
6. Incident deduplication (chapter 15) as the main lever at scale.

# ADR-021 — Cost Optimization: Avoid the Call, Budget Before It, Meter After It, Route by Cost Within Policy

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-1, DA-26, DA-33, DA-46/48, DA-66, DA-67, DA-70, DA-72, DA-75 | ADR-007, ADR-010, ADR-015 |

## Context

The main variable cost of an AI diagnostic system is **how often and how expensively it calls an LLM**. The first gateway checked an estimated cost per call against a fixed cap, so a diagnosis with several calls (ReAct steps, retries, failover) never accumulated spend (DA-67). Usage was estimated rather than metered. The graph used to call the LLM even when the result would be discarded for weak evidence (DA-75). The target segment explicitly includes customers for whom SAP AI Core's fixed costs are prohibitive.

## Decision

1. **Avoid the call:** rule engine first; escalation pre-check sends weak-evidence cases to a human **before** any LLM call.
2. **Small prompts:** top-1 chunk, smart truncation.
3. **Budget per diagnosis** (`diagnosis_budget_usd`, default USD 1.00, 25 % reserve): token estimate (`cl100k_base`, fallback `len//4`) × registry price; a candidate is ineligible if it does not fit.
4. **Meter reality:** persist provider `usage_metadata`; ledger records estimated vs actual cost and the deviation.
5. **Cost-aware routing within policy:** the policy engine scores eligible candidates by cost and latency only **after** sovereignty, capability and circuit constraints.
6. **Local-first inference** with zero marginal token cost.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Avoid → budget → meter → route within policy, local-first | Chosen |
| B | Per-call cost cap only | Previous state; replaced by DA-67 |
| C | Always use the cheapest cloud model | Dossier analysis; ignores sovereignty and quality |
| D | Escalate to a paid model when the local answer looks weak | DA-44 prepared the signal; tier-3 paid escalation deliberately not implemented |
| E | Response caching | Dossier analysis; not yet implemented |

## Evaluation Criteria

Cost per incident · Predictability (no runaway diagnoses) · Accuracy of cost data · Quality impact · Compliance with sovereignty.

## Selected Option

**A.**

## Rationale

- Each percentage point of deterministic deflection removes LLM cost linearly. That lever is larger than model price differences.
- A task-level budget bounds the worst case of agentic loops.
- Real metering turns FinOps into data (dashboards, ledger) instead of estimates.
- Hard constraints first, preferences second: cost optimisation can never violate sovereignty.

## Trade-offs

| Gained | Given up |
|---|---|
| Low, bounded cost per incident | Some cases routed to humans that a paid model might have answered |
| Accurate cost visibility | Registry pricing must be maintained |
| Zero marginal cost locally | Hardware and operations for local inference |

## Consequences

- Without registry prices, the code assumes a flat USD 0.01/1K tokens for OpenAI/Azure. That overestimates small models and can make the budget reject cheap candidates, so real prices must be loaded.
- Budget ledger is in memory per process (valid while a diagnosis runs on one replica).

## Risks

- TCO comparison relies on a single third-party source and is stale (TD-18).
- No deduplication or caching yet, which are the largest levers at scale (chapter 15).

## Evidence

- ✅ `packages/core/src/app/llm/budget.py`, `packages/core/src/app/llm/routing.py::evaluate_routing`, `packages/core/src/app/llm/gateway.py::invoke_via_gateway`, `packages/core/src/app/admin/metering.py`
- ✅ `packages/core/src/app/admin/models.py` (`llm_models.price_in_per_1m`, `price_out_per_1m`, `monthly_limit_tokens`; `llm_budget_ledger`)
- ✅ `tests/test_budget_ledger.py`, `tests/test_metering.py`, `tests/test_metrics_finops.py`, `tests/test_incident_escalation_cost.py`
- 📄 retired historical material (not validated evidence)

## Revisit Criteria

- Pilot data on rule/HITL deflection and tokens per diagnosis → recompute break-even, tune budget defaults.
- Volume ≥ 10× → incident fingerprint deduplication and semantic cache; prompt caching where providers support it.
- A paid tier-3 escalation becomes desirable → implement it behind the same budget and sovereignty policy (DA-44 signal is ready).

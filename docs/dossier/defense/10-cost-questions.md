# Cost Questions

## Q10.1 — How much does a diagnosis cost?

**Short answer.** It depends mostly on **how often the LLM is called**, not on which model:
- Rule-engine answers cost zero tokens.
- Weak-evidence cases go to a human without an LLM call.
- Local inference has zero marginal token cost.
- Cloud cost = tokens × price, metered from the provider's real usage and stored per incident (`cost_usd`).

The figure I'd commit to after a pilot is the p95 cost per incident; the safety net is a USD 1.00 budget per diagnosis.

**Deep answer.** Cost per incident = infrastructure share + P(LLM path) × Σ tokens × price. Each percentage point of deterministic deflection removes LLM cost linearly. That's why the rule engine and the pre-LLM human-review gate are cost features as much as quality features.

**Evidence.** ch. 17; ADR-021; `packages/core/src/app/llm/budget.py`.

---

## Q10.2 — How do you prevent a runaway agent from burning budget?

**Short answer.** Each diagnosis opens a budget. Before every call, the estimated cost (tokens via `cl100k_base` × registry price) times 1.25 (reserve) must fit in what remains, or that candidate is ineligible. After the call, real usage is charged. ReAct is limited to 8 steps; non-retryable failure classes stop immediately; per-model monthly token limits exist in the registry.

**Self-critique.** Without real prices in the registry, a flat USD 0.01/1K tokens default overestimates small cloud models and can wrongly reject them. Production must load real prices.

---

## Q10.3 — Local vs cloud vs SAP AI Core: which is cheaper?

**Short answer.** Compare measured workload costs, infrastructure amortisation,
energy, operations and the customer's actual provider prices. The earlier
commercial comparison was removed; there is no validated break-even threshold
or ranking between local inference, cloud APIs and SAP AI Core.

**Evidence scope.** Chapter 17 §17.4 defines what still needs to be measured.

---

## Q10.4 — What would you optimise first at scale?

**Short answer.**
1. Deduplicate alert storms (the biggest lever).
2. Measure and raise the rule-engine deflection rate.
3. Prompt caching on the stable, versioned prefix.
4. Route cheaper eligible models for low-risk domains through the policy engine's cost scoring.
5. A retention policy, so storage stops growing unbounded.

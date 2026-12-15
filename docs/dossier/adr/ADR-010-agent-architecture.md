# ADR-010 — Agent Architecture: Deterministic Supervisor, Domain Specialists, Bounded ReAct, Human-in-the-Loop

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-22, DA-44, DA-63, DA-69, DA-75 | ADR-001, ADR-011, ADR-012 |

## Context

A single diagnosis node with a fixed "SAP integration specialist" persona handled every incident, so a Salesforce webhook incident got OData/IDoc/RFC expertise (DA-22). Later, when evidence was weak the graph still called the LLM and then discarded its result, paying for inference that was never used (DA-75).

## Decision

- **Supervisor** classifies the domain (`sap` / `saas` / `generic`) **deterministically** from the YAML skill index (no LLM), before the connector runs.
- **Three specialists** share one core (`_run_diagnosis_agent`) and differ only in persona.
- Inside each specialist, the sequence is **rule engine → escalation pre-check → (HITL) or bounded ReAct (≤ 8 steps, one optional tool) → guardrails**.
- **HITL:** when the escalation signal fires, the node calls `interrupt()` **before** any LLM call (with checkpointing). A reviewer resumes via `POST /incidents/{id}/review` with approve, edit or reject.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Deterministic supervisor + persona specialists + bounded ReAct + HITL before LLM | Chosen |
| B | LLM-based router/supervisor | Rejected in DA-22 (cost, non-determinism) |
| C | Single generic agent | Original design; rejected in DA-22 |
| D | Collaborative multi-agent (debate, critic agents) | Dossier analysis |
| E | HITL after the LLM call | Previous behaviour, rejected in DA-75 (paid inference discarded) |
| F | Escalation driven by the LLM's self-reported confidence | Rejected (DA-16/44: self-assessment unreliable) |

## Evaluation Criteria

Reproducible routing · Domain-appropriate expertise · Cost per incident · Human accountability on weak evidence · Testability · Latency.

## Selected Option

**A.**

## Rationale

- Routing is a lookup on `interface_type` (plus keyword fallback). An LLM router would add cost and variance to a decision code can make perfectly.
- Personas are the cheapest way to get domain expertise: one prompt template, three expert framings.
- Agency is confined to deciding whether external context is needed (web tool), with a step limit, so cost and runtime stay bounded.
- Deciding to involve a human **before** spending on inference both saves cost and keeps the reviewer from anchoring on a weak AI answer.

## Trade-offs

| Gained | Given up |
|---|---|
| Deterministic, testable routing | Classification limited to `interface_type` and ~11 SAP keywords (DA-22 limitation) |
| Bounded cost and runtime | Less autonomous investigation |
| Human accountability on weak evidence | Real pause requires `CHECKPOINTING_ENABLED` (Postgres); otherwise a pending report |

## Consequences

- Adding a domain = YAML + persona, no graph change (DA-63).
- `agent_domain`, `llm_provider_used`, escalation reason are exposed in the response (transparency).
- With a demo connector and no RAG hit, the pre-check routes to HITL without calling the LLM (expected; visible in demos).

## Risks

- No measurement yet that the SAP persona beats the generic one on real SAP cases (DA-22 limitation 3).
- Escalation thresholds uncalibrated (TD-07).

## Evidence

- ✅ `packages/core/src/app/agent/supervisor.py::classify_domain`, `packages/core/src/app/agent/graph.py::_route_to_specialist`, `packages/core/src/app/agent/prompts.py::persona_for`
- ✅ `packages/core/src/app/agent/escalation.py::compute_escalation_signal`, `packages/core/src/app/agent/escalation.py::Reason`
- ✅ `packages/core/src/app/main.py::review_incident_endpoint`, `packages/core/src/app/models/models.py::ReviewIncidentRequest`
- ✅ `tests/test_supervisor.py`, `tests/test_nodes_multiagent.py`, `tests/test_hitl.py`, `tests/test_escalation.py`
- 📏 DA-44 empirical run (2026-09-28): weak curated evidence caught by `curated_tier_weak`; IDoc 51 control `grounded`

## Revisit Criteria

- Evaluation shows persona specialists add no measurable value → collapse to one specialist (simpler).
- A class of incidents needs multi-step investigation across systems → add a dedicated investigative sub-agent with its own bounded loop and evaluation.
- Verified data allows calibrating escalation → replace thresholds with a fitted model.

# ADR-001 — Overall Architecture: Modular Monolith with a Deterministic Agentic Pipeline

| Status | Consolidates | Related |
|---|---|---|
| Accepted (consolidated 2026-10-21) | DA-3, DA-15/16, DA-22, DA-26, DA-33, DA-44, DA-75 | ADR-002, ADR-010, ADR-019, ADR-020 |

## Context

IIC must diagnose integration incidents across SAP and non-SAP systems. It has to be **trustworthy enough to act on, auditable, cheap for known errors, deployable without SAP AI Core, and operable by one architect**. The pipeline stages (fetch facts → retrieve knowledge → match rules → reason → bound confidence → report) share one request-scoped state and run in seconds for rule hits and tens of seconds for LLM cases.

Two forces pull against each other: the LLM is needed for the long tail of free-text incidents, and the LLM is the least reliable component in the system.

## Decision

Build a **modular monolith** (one image; API and worker roles) whose core is an **explicit LangGraph state machine**. The control flow is deterministic code. DA-95 preserves this runtime design in Copilot Platform. The IIC product owns its shell and deployment and consumes the public SDK. The LLM is called inside a single node type, only after the rule engine and the evidence-based escalation pre-check have declined to answer, and its output is bounded by guardrails that are also code.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Modular monolith + deterministic state machine, LLM confined to one step | Chosen |
| B | Microservices, one per stage (connector, retrieval, reasoning, reporting) | Dossier analysis |
| C | Autonomous LLM agent that plans its own tool calls end to end | Rejected in DA-22 ("no LLM in classification") and DA-3 ("guardrails in code") |
| D | Pure rules/workflow, no AI | Covered as a subset: the rule engine (DA-33) |
| E | SaaS AIOps or SAP AI Core-native solution | `README.md` "Why it exists"; TCO analysis |

## Evaluation Criteria

Auditability · Reproducibility · Cost per incident · Latency · Coverage of unseen incidents · Operational simplicity · Deployability without BTP AI · Change velocity for a single maintainer.

| Criterion | A | B | C | D | E |
|---|---|---|---|---|---|
| Auditability | ++ | + | − | ++ | ± |
| Reproducibility | ++ | ++ | −− | ++ | ± |
| Cost per incident | ++ | + | −− | ++ | − |
| Unseen incidents | + | + | ++ | −− | + |
| Operational simplicity | ++ | −− | + | ++ | + |
| Deployable without BTP AI | ++ | ++ | ++ | ++ | −− |

## Selected Option

**A.** Modular monolith with an explicit graph: `supervisor → connector → retrieve → {sap|saas|generic}_diagnose → report`, optional GraphRAG nodes decided when the graph is built.

## Rationale

- Routing, rule matching, admissible evidence, confidence caps and escalation are decisions that must be **identical on replay**, so they are code (P1/P2 in chapter 05).
- The stages share state and run sequentially. Network boundaries between them would add latency and partial-failure modes without any independent scaling need; the whole API scales horizontally behind an HPA instead.
- An LLM-planned flow would make cost and behaviour per incident unbounded and hard to test. The bounded ReAct inside the specialist (≤ 8 steps, one tool) keeps agency only where it pays off.

## Trade-offs

| Gained | Given up |
|---|---|
| Reproducible decisions, simple testing of the real graph, one deployable | Independent scaling and technology choice per stage |
| LLM cost only on the long tail | Some flexibility an autonomous agent would have on novel multi-step investigations |
| Single choke point for AI governance | A larger codebase in one process (TD-01/02) |

## Consequences

- Every channel (REST, MCP, A2A, events) calls the same `run_diagnosis`; there is one response contract.
- The orchestration diagram can be **generated from code** and tested (`tests/test_diagramas.py`).
- Bulkhead (4 concurrent invocations per process) and timeouts are process-level concerns.
- Large modules accumulated (`packages/core/src/app/agent/nodes.py`); splitting them is tracked as debt.

## Risks

- Monolith modules grow without enforced layer boundaries (no import-linter; mypy covers 9 modules, IIC-AUD-316).
- A hung LLM call is not cancellable inside the thread pool (TD-05).

## Evidence

- ✅ `packages/core/src/app/agent/graph.py::build_graph`, `packages/core/src/app/agent/graph.py::run_diagnosis`
- ✅ `packages/core/src/app/agent/supervisor.py::classify_domain` (no LLM), `packages/core/src/app/agent/rules.py::match_known_error`, `packages/core/src/app/agent/escalation.py::compute_escalation_signal`
- ✅ `tests/test_casos_de_uso.py` (real graph, stubbed edges), `tests/test_diagramas.py`
- 📏 k3d run: the same image serves rule-engine and LLM diagnoses (`docs/EVIDENCIA_K3D_2026-10-18.md`)

## Revisit Criteria

- One stage needs independent scaling or a different runtime, e.g. the reranker on GPU or inference as a shared service → extract **that** stage as a service.
- Multiple teams need to own parts of the pipeline.
- Requirements emerge for multi-step autonomous investigation where a bounded agent loop measurably beats the fixed graph on a verified dataset.

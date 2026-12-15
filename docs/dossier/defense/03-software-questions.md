# Level 3 — Software Architecture Questions

## Q3.1 — Why this application structure?

**Short answer.** It's layered by role: interface → application (agent graph, queue, services) → domain services (RAG, LLM control, contracts, redaction) → infrastructure adapters (connectors, DB, metrics, config). Diagnosis is one feature reached through many channels, so grouping by role keeps every channel thin. MCP, A2A and the event consumer each just build an `IncidentRequest` and call `run_diagnosis`.

**Trade-offs.** The layering is a convention, not enforced: no import-linter; mypy covers 9 modules (IIC-AUD-316). Some modules grew large (`nodes.py` ~1.6k lines).

**Evidence.** ch. 06 §6.2; `packages/core/src/app/` tree.

**Follow-ups.** "How would you enforce it?" → import-linter contract plus mypy/pyright in CI (ch. 12 §12.8).

---

## Q3.2 — Why LangGraph and not plain Python, or another orchestrator?

**Short answer.** The pipeline *is* a state machine, and LangGraph makes it explicit: typed state, conditional edges, compile-time shape, checkpointing for human-in-the-loop (`interrupt` / `Command(resume)`), and a structure I can generate a diagram from and test. Plain Python would have needed a hand-made checkpoint and resume mechanism for HITL.

**Trade-offs.** API churn in the LangChain ecosystem, which I mitigate with a lock file and a thin usage surface; the nodes are plain functions, so moving to another orchestrator would take days, not months.

**Alternatives / why not.** Temporal or Airflow are built for long-running workflows and would be operationally heavy for seconds-long transactions. A custom loop would mean reinventing checkpointing.

**Evidence.** `packages/core/src/app/agent/graph.py`; DA-69/75; `tests/test_diagramas.py`.

---

## Q3.3 — Which design patterns did you use, and why?

**Short answer.**
- **State machine** (control flow).
- **Registry + Strategy** (connectors, skills).
- **Chain of responsibility** (rule → escalation → LLM → guardrails).
- **Facade** (AI Gateway as the single LLM entry point).
- **Policy engine** (eligibility first, scoring second).
- **Circuit breaker** and **bulkhead** (resilience).
- **Idempotent consumer** (events).
- **Repository** (persistence).
- **Immutable value objects** (`EscalationDecision`, `ConnectorResult`, `RoutingDecision`).
- **Null object** (graceful fallbacks).

Each one answers a concrete problem; none is there for decoration.

**Deep answer: the one I'd pick to explain.** The policy engine's two phases. Hard constraints (sovereignty, capability, circuit, budget) eliminate candidates; only then do preferences (cost, latency) rank the survivors. That makes it impossible for a cheap provider to "outscore" a data-protection rule.

**Evidence.** ch. 06 §6.4; `packages/core/src/app/llm/routing.py::evaluate_routing`.

---

## Q3.4 — How is coupling controlled?

**Short answer.** Through stable contracts at the volatile edges:
- `ConnectorResult` for every system.
- LangChain's `BaseChatModel` for every LLM.
- An embedding interface for Ollama or fastembed.
- `IncidentRequest`/`DiagnosisResponse` for every channel.
- YAML skill contracts for capabilities.

The core never imports a vendor SDK directly, except inside its adapter.

**Trade-offs.** Settings are a global singleton rather than injected. That's simpler in a monolith, but tests need fixtures to isolate it (TD-04).

**Evidence.** `packages/core/src/app/connectors/base.py`, `packages/core/src/app/llm/factory.py`, `packages/core/data/skills/`.

---

## Q3.5 — How is extensibility achieved?

**Short answer.** Adding a connector means one class plus a registry entry, then wiring nine surfaces. A gate fails the build if any surface is missing. Adding a domain means a YAML skill plus a persona. Adding an LLM origin is configuration (registry or `.env`) under the same policy. Adding a rule means data in the SKOS taxonomy or a rule entry.

**Evidence.** DA-59 (9-surface checklist), gate `connector_reachable`, DA-63.

**Follow-ups.** "What breaks most often when extending?" → forgetting a surface. That's exactly why the gate exists.

---

## Q3.6 — How do you handle errors?

**Short answer.** By class:
- Invalid input → 422 with a field pointer.
- Auth → 401 plus brute-force counters.
- Capacity → 503 + `Retry-After`.
- Infrastructure down → degrade the feature.
- LLM transport failure → circuit, backoff, eligible fallback.
- LLM application error → propagate, never masked.
- Policy violation → explicit error.
- Unexpected → only an `error_id` to the client.
- Persistence failure → logged; the diagnosis is still returned.

**Rationale.** Outages should degrade; bugs should surface.

**Evidence.** ch. 06 §6.6; ADR-020.

---

## Q3.7 — Is the code clean? Where is it not?

**Short answer.** The core contracts are clean, but I'll point to the debt myself:
- `nodes.py` mixes guardrails, evidence, web search and XAI.
- The admin routes and the quality-gate module are large.
- There's no type checker.
- Some features landed as modules before being wired end to end: the NER validator (DA-80) and the rollback tables (DA-82).

All of it is in a debt register with pay-off triggers.

**Evidence.** ch. 18 TD-01…TD-12.

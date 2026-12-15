# ADR-011 — Tool Architecture: Minimal Read-Only Tools, Declarative Capability Contracts, Fail-Closed Enforcement

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-19, DA-27, DA-57, DA-63, DA-71 | ADR-006, ADR-010, ADR-013 |

## Context

Tools are where an LLM's output becomes an action. An external review pointed out that **once write tools exist, prompt injection becomes an operational authorisation problem, not just an answer-quality problem** (DA-27). Web search had been an unconditional tool, which made it an egress path for incident data (DA-57), and its results reached the LLM without sanitisation (DA-71).

## Decision

1. **Inside the graph:** a single tool, `web_search_tool`, available **only** when `WEB_SEARCH_ENABLED`, the `WEB_SEARCH_POLICY` and an **approved source** for the `interface_type` all allow it. The query is sanitised, and results are sanitised, truncated and delimited as untrusted data.
2. **Exposed to agents (MCP):** read-only tools only (`diagnose_incident`, `list_connectors`).
3. **Capability contracts are data:** `packages/core/data/skills/*.yaml` declare `risk_level`, `destructive`, `scopes_required`, `approval_required`, `data_sensitivity`, timeouts and domains.
4. **Enforcement is fail-closed:** `enforce()` is the first line of every tool, and an unregistered tool is denied.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Minimal read-only tools + YAML contracts + fail-closed `enforce()` | Chosen |
| B | Rich toolset (connectors as LLM-callable tools, remediation actions) | Dossier analysis |
| C | Hardcoded registry dict in code | Previous state; replaced by YAML in DA-63 |
| D | Web search always available | Previous behaviour; restricted by DA-57 |
| E | Default-allow with a deny list | Rejected in DA-27 (security requires deny-by-default) |

## Evaluation Criteria

Blast radius of prompt injection · Data egress control · Auditability of capabilities · Ease of adding capabilities safely · Usefulness to agents.

## Selected Option

**A.**

## Rationale

- Connectors are called **by code** in the graph, not by the LLM, so the model cannot choose which system to query or with which identifier.
- Declarative contracts let security review a capability as data, and give the supervisor and the registry one shared source of truth.
- Fail-closed makes the **future** safe: a write tool such as `restart_iflow` cannot be exposed by accident.

## Trade-offs

| Gained | Given up |
|---|---|
| Tiny attack surface; injection cannot act | Agents cannot ask IIC to *do* things |
| Controlled web egress | Web context unavailable for most interface types until sources are approved |
| Capabilities reviewable as data | One more artefact type to version (YAML), checked by gates |

## Consequences

- The Dockerfile must copy `packages/core/data/skills/` (gate-checked); `DEFAULT_SKILLS_DIR` is anchored to the package, not the CWD (DA-63 bug fix).
- `approval_required` exists in the contract, but nothing produces an approval token yet. The HITL endpoint is the natural approval channel.

## Risks

- Pattern-based sanitisation is not complete (defence in depth only).
- No per-key scopes on MCP yet.

## Evidence

- ✅ `packages/core/src/app/mcp/policy.py::enforce`, `packages/core/src/app/mcp/skill_registry.py::load_skills`, `packages/core/data/skills/diagnose_incident.yaml`, `packages/core/data/skills/list_connectors.yaml`
- ✅ `packages/core/src/app/agent/nodes.py::_web_search_allowed`, `packages/core/src/app/agent/nodes.py::sanitize_untrusted_input`
- ✅ `tests/test_mcp_policy.py`, `tests/test_skill_registry.py`, `tests/test_web_search_tool_guardrails.py`, `tests/test_web_search_injection.py`, `tests/test_web_search_sources.py`

## Revisit Criteria

- Governed remediation enters scope → write tools with `destructive: true`, `approval_required: true`, per-key scopes, audit, and approval via HITL; start with reversible actions.
- An enterprise search API replaces DuckDuckGo → new approved-source model per tenant.

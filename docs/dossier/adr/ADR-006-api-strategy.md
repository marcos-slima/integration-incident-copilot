# ADR-006 — API Strategy: Five Surfaces, One Pipeline, One Contract

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-14, DA-18, DA-19, DA-23, DA-43, DA-54, DA-73 | ADR-003, ADR-005, ADR-011, ADR-014 |

## Context

IIC's consumers are humans (UI), machines (scripts, ITSM), event brokers and other AI agents. Agents are converging on **MCP** (tools for a model) and **A2A** (agent-to-agent task delegation). Every additional surface risks duplicated logic, divergent behaviour and a larger attack surface.

## Decision

Use REST, CloudEvents, MCP and A2A adapters over the same diagnosis pipeline. Synchronous REST returns `DiagnosisResponse`; MCP wraps the result; A2A serializes a task; async REST and webhook acknowledge acceptance. REST and MCP share `X-API-Key`. A2A, events and admin have dedicated keys. A valid user session is accepted by the REST handlers that declare that dependency.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Five thin surfaces over one pipeline, a key per surface | Chosen |
| B | REST only; agents integrate via REST | Dossier analysis |
| C | GraphQL | Dossier analysis |
| D | MCP authentication via the SDK's OAuth2 `TokenVerifier` | Rejected in DA-19: keep one authentication mechanism across HTTP surfaces |
| E | Session cookie accepted on all surfaces | Rejected in DA-54: machine surfaces keep dedicated keys |

## Evaluation Criteria

Reach into agent ecosystems (Joule-class, ITSM copilots) · Behavioural consistency · Blast radius of a leaked credential · Implementation cost per surface · Discoverability (OpenAPI, agent card).

## Selected Option

**A.**

## Rationale

- MCP and A2A are the protocols through which agent platforms discover and call specialists. Exposing them costs a thin adapter each, because the pipeline is shared ("zero duplicated logic for the third time" — DA-19).
- **Credential isolation** limits blast radius: a webhook secret stored in an external monitor cannot open `/diagnose`, A2A or admin (DA-23); a browser cookie cannot open machine surfaces (DA-54).
- GraphQL adds nothing for a single-operation, request/response domain.

## Trade-offs

| Gained | Given up |
|---|---|
| Native reach into agent ecosystems | Five surfaces to secure and test (RBAC matrix, DA-91) |
| Consistent behaviour | MCP uses the same key as REST (no MCP-specific scopes yet) |
| Small blast radius per key | Key management overhead (4 keys + session secret) |

## Consequences

- The RBAC and per-transport suites verify the protected routes in their fixtures.
- `GET /llm/policy` exposes the effective AI policy as an API, for auditors.
- A2A non-blocking mode returns `working`; the client polls with `tasks/get` (Redis task store across replicas).

## Risks

- Protocol churn: the MCP SDK v2 renamed `FastMCP` → `MCPServer`; the current core declares `mcp>=2.0,<3`, addressing the historical v1 floor; retest on upgrades (IIC-AUD-307).
- A2A specification still evolving (0.3).

## Evidence

- ✅ `packages/core/src/app/main.py` (REST, events, review/verify, `/llm/policy`), `packages/core/src/app/mcp/server.py`, `packages/core/src/app/a2a/server.py`, `packages/core/src/app/a2a/agent_card.py`
- ✅ `packages/core/src/app/api_errors.py` (stable error codes)
- ✅ `tests/test_rbac_comprehensive.py`, `tests/test_mcp.py`, `tests/test_a2a.py`, `tests/test_api.py`

## Revisit Criteria

- Enterprise IdP integration (IAS/Entra) → OAuth2/OIDC on machine surfaces with scopes; MCP authorization per the MCP spec's enterprise auth.
- A2A/MCP reach 1.0 with breaking changes → version the endpoints.
- Write tools are introduced → per-tool scopes on MCP keys (ADR-011).

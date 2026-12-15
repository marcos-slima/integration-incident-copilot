# ADR-003 — Integration Architecture: Canonical Contract, Channel Adapters, Read-Only Connector Registry

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-22, DA-34, DA-56, DA-58, DA-59, DA-52 | ADR-005, ADR-006, ADR-011 |

## Context

Incidents arrive from people, ITSM tools, monitors, brokers and other agents, and the facts behind them live in ten different systems (CPI, ECC/S4 via RFC, PO/PI, CAP, SuccessFactors, APIM, Ariba, ServiceNow, Salesforce, Workday). Early versions used a fixed "SAP integration specialist" persona for every incident, which contradicted the product principle that SAP is one vendor among equals (DA-22).

## Decision

1. **One canonical contract** inside: `IncidentRequest` → `DiagnosisResponse` (with `Evidence`).
2. **Thin channel adapters** that only translate into the canonical request.
3. **Connectors as a registry of read-only adapters** with one shared contract, `fetch(identifier) → ConnectorResult`. They **never raise**: errors become `status="error", is_fallback=True`.
4. Real vs demo mode is decided by **one setting per connector**. Adding a connector requires wiring **9 surfaces**, enforced by a gate.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Canonical model + adapters + registry (read-only) | Chosen |
| B | Route all connectivity through SAP Integration Suite (CPI as the only integration layer) | Dossier analysis |
| C | Consume external MCP servers as connectors | Recorded as deferred in DA-19 ("migrating connectors to consume external MCP is out of scope") |
| D | Let connectors raise and handle errors in the graph | Rejected by the connector contract (DA-59) |
| E | SAP-centric design with SaaS as add-ons | Rejected in DA-22 |

## Evaluation Criteria

Vendor neutrality · Robustness to partial failure · Effort to add a connector · Ability to run without customer middleware · Evidence quality (real vs simulated facts) · Security (no write access).

## Selected Option

**A.**

## Rationale

- A canonical contract makes every channel behave identically and keeps one evidence model.
- "Never raise" turns connector failures into **evidence of lower trust** (`simulated`, fallback cap 0.4) instead of pipeline failures. That matches the fail-soft availability principle.
- Read-only connectors mean that a prompt injection, at worst, produces a bad recommendation, never a bad action.
- Requiring CPI as the only integration layer (B) would exclude non-SAP-centric customers and PO-only landscapes, and add a dependency to diagnose problems *in* that same middleware.

## Trade-offs

| Gained | Given up |
|---|---|
| Multi-vendor by construction; uniform evidence | Each connector maintains its own API knowledge |
| Degraded but useful answers when systems are down | Silent demo mode if a setting is missing (mitigated by `/health` showing `mock`/`misconfigured`) |
| No write risk | No remediation (deliberate, see ADR-011) |

## Consequences

- Coverage is **calculated**, not claimed: SAP product × mechanism map with `dedicated`/`generic`/`absent` (DA-58; 167/243 combinations covered).
- Contract drift detection uses a **segregated** interface (`fetch_contract`) that only OData implements (DA-52).
- `IncidentRequest.connector_source_system` enables correlation with the systems catalogue (DA-50).

## Risks

- Six of the ten connectors have not been validated against a real tenant; APIM's schema is speculative and PO uses a non-public API.

## Evidence

- ✅ `packages/core/src/app/models/models.py::IncidentRequest`, `packages/core/src/app/models/models.py::DiagnosisResponse`
- ✅ `packages/core/src/app/connectors/base.py::ConnectorResult`, `packages/core/src/app/connectors/__init__.py::get_connector`, `packages/core/src/app/connectors/base.py::validate_identifier_charset`
- ✅ Gate `connector_reachable`; `data/connector_coverage.yaml`
- 📏 Live validation: ServiceNow (PDI), Salesforce (Developer Edition), CAP (BTP Trial), RFC logon (ABAP Cloud Developer Trial) — `docs/en/CONNECTORS.md`
- ✅ `tests/test_connectors.py` with recorded cassettes

## Revisit Criteria

- Write operations are required (remediation) → separate write-capable tools behind the capability registry and human approval (ADR-011), never by extending `fetch`.
- A customer standardises integration access through Integration Suite/APIM → add a "via-middleware" connector mode instead of replacing direct connectors.
- MCP servers from vendors become the standard way to expose operational data → evaluate option C per vendor.

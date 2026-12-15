# ADR-014 — Identity: Credential per Surface, Session Cookies for Humans, No Silent Open Mode

| Status | Consolidates | Related |
|---|---|---|
| Accepted; IdP federation pending | DA-18, DA-23, DA-27, DA-46, DA-54, DA-55, DA-91 | ADR-006, ADR-013 |

## Context

Early on, `/diagnose` and `/a2a` were usable without authentication when no key was configured. Later the web UI reused the machine `X-API-Key`, forcing end users to copy a server secret from `.env` into the browser (DA-54). The deployment targets may not have an enterprise IdP available (local, k3d), but BTP customers will have IAS/XSUAA.

## Decision

- **Machines:** a dedicated key per surface (REST/MCP `API_KEY`, `A2A_API_KEY`, `EVENT_MESH_API_KEY`, `ADMIN_API_KEY`), compared with `compare_digest`, with per-IP failure counters.
- **Humans:** `POST /auth/login` → HMAC-signed session cookie (`HttpOnly`, `SameSite=Strict`, TTL 8 h) accepted **only** on `/diagnose` and the human-loop endpoints. PBKDF2-SHA256 at 600k iterations. Admin-managed users with two-step activation (e-mail token, phone code). Session revocation per session and per user.
- **No silent open mode:** without keys, development gets ephemeral keys plus a warning; `REQUIRE_AUTH=true` refuses to start; login with no users is closed.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Key per surface + session for humans | Chosen |
| B | One shared API key everywhere, including the UI | Rejected in DA-54 |
| C | OIDC/SAML federation (IAS, Entra ID) from the start | Dossier analysis; deferred (no IdP in dev/k3d targets) |
| D | MCP OAuth via SDK `TokenVerifier` | Rejected in DA-19 (single mechanism for HTTP surfaces) |
| E | Open mode when unconfigured | Rejected in DA-18 |

## Evaluation Criteria

Blast radius of credential leaks · Usability for end users · Works without an IdP · Path to enterprise IdP · Brute-force resistance.

## Selected Option

**A**, with **C** as the planned evolution.

## Rationale

- Each credential lives in the layer it belongs to: users never see infrastructure secrets, and machine surfaces never accept browser cookies.
- Works in every environment without external dependencies, while the edge (APIRule JWT) can add federation without changing the app's model.

## Trade-offs

| Gained | Given up |
|---|---|
| Isolated blast radius | Several secrets to rotate |
| Usable UI login | Local user store instead of corporate identities |
| Deployable anywhere | No roles yet: every active user can diagnose, review and verify |

## Consequences

- RBAC test matrix across all endpoints (DA-91).
- Reviewer identity in HITL/verify is recorded as `human`/`system`, not a named user from an IdP.

## Risks

- No role separation between analyst, reviewer and admin in the UI.
- `tenant_id` persisted, but isolation is not fail-closed (IIC-AUD-208/DA-79).

## Evidence

- ✅ `packages/core/src/app/auth.py::sign_session`, `packages/core/src/app/auth.py::verify_session`, `packages/core/src/app/auth.py::hash_password`, `packages/core/src/app/auth_guard.py::check_key`, `packages/core/src/app/admin/security.py::verify_admin_key`, `packages/core/src/app/webusers.py`
- ✅ `tests/test_auth.py`, `tests/test_rbac.py`, `tests/test_rbac_comprehensive.py`, `tests/test_webusers.py`
- 📏 k3d: `POST /diagnose` without key → 401

## Revisit Criteria

- First enterprise/BTP customer → OIDC login (IAS/Entra), roles `analyst`/`reviewer`/`admin`, APIRule JWT; named reviewer identities in the audit trail.
- Multi-tenant operation → tenant claim from the token, enforced in the pipeline and storage.

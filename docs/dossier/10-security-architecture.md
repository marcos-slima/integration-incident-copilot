# 10 — Security Architecture

> **Review note.** The flags govern data egress and credential checks per interface. Platform ownership, controls under test and deployment validation are recorded separately. A persisted tenant field is not an authenticated tenant boundary. [Auth and routes](../../packages/core/src/app/main.py).

Security in IIC follows one rule: **deny by default at every trust decision, degrade gracefully only for availability.** This chapter covers identity, access, secrets, data, network and AI security, and ends with the open findings from the independent audits.

## 10.1 Trust boundaries and threat surface

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    U["<b>Untrusted callers</b><br/>browser · webhook · broker<br/>MCP / A2A agents"]
    E["<b>Edge controls</b><br/>key per surface · session<br/>rate limit · brute-force guard<br/>Pydantic limits · CSP"]
    P["<b>Pipeline</b><br/>sanitise + redact all<br/>untrusted text<br/>read-only tools"]
    G["<b>AI Gateway</b><br/>sensitivity × real origin<br/>fail-closed"]
    X["<b>Untrusted outputs</b><br/>LLM · web · RAG chunks<br/>connector payloads"]
    S[("<b>At rest</b><br/>Fernet: credentials,<br/>evidence_json")]
    U --> E --> P --> G --> X
    X -.->|treated as data| P
    P --> S
    classDef u fill:#fdeeee,stroke:#b35c5c,color:#1a1a1a
    classDef c fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef s fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class U,X u
    class E,P,G c
    class S s
```

| STRIDE | Main threat in IIC | Primary control | Evidence |
|---|---|---|---|
| **Spoofing** | Forged caller on any surface | One secret per surface, `compare_digest`, per-IP failure counters | ✅ `packages/core/src/app/auth_guard.py::check_key` |
| **Tampering** | Prompt/template altered; injected instructions in logs or chunks | `prompt_digest` provenance + gate; `sanitize_untrusted_input` | ✅ DA-53; `packages/core/src/app/agent/nodes.py::sanitize_untrusted_input` |
| **Repudiation** | Diagnosis or verification denied/altered | Provenance (model, prompt digest, trace id) per incident; append-only contracts; `verified_by`/`verified_at` | ✅ `incidents` columns; migration 011 |
| **Information disclosure** | Production data to cloud LLM, logs, traces, web | Sovereignty policy, redaction, Langfuse mask, web egress policy | ✅ DA-30/39/43/57 |
| **Denial of service** | Request floods; slow LLM calls exhausting workers | Rate limits, semaphore(4) + 503, timeouts, per-diagnosis budget | ✅ `packages/core/src/app/rate_limit.py`, `packages/core/src/app/agent/graph.py` |
| **Elevation of privilege** | Agent invoking an unintended capability | Fail-closed capability registry; no write tools | ✅ `packages/core/src/app/mcp/policy.py` |

> Note: `docs/SECURITY.md` contains a STRIDE table with statements that do not match the code. For example, it says API keys are validated against `web_users` and that a changed prompt digest causes rejection. In the code, keys are compared with settings, and the digest is used for provenance and the quality gate. This chapter follows the code; `docs/SECURITY.md` needs a correction. ⚠️

## 10.2 Identity and authentication

| Principal | Mechanism | Storage of the secret | Evidence |
|---|---|---|---|
| Human (web UI) | `POST /auth/login` → HMAC-SHA256-signed session cookie: `HttpOnly`, `SameSite=Strict`, `Secure` configurable, TTL 8 h | Passwords as PBKDF2-SHA256, 600,000 iterations (OWASP 2023) in `WEB_UI_USERS` or `web_users` | ✅ `packages/core/src/app/auth.py::sign_session`, `packages/core/src/app/auth.py::session_cookie_kwargs` |
| Human onboarding | Admin creates user → e-mail token (24 h) → phone code (10 min, single use, attempts counted) → `active` | Hashed codes | ✅ `packages/core/src/app/webusers.py`; DA-55 |
| Machine: REST | `X-API-Key` (`API_KEY`) | Env / K8s Secret | ✅ `packages/core/src/app/main.py::verify_api_key` |
| Machine: MCP | Same `X-API-Key`, ASGI middleware on `/mcp` | Same | ✅ `packages/core/src/app/mcp/server.py` |
| Machine: A2A | `A2A_API_KEY` (dedicated) | Same | ✅ `packages/core/src/app/a2a/server.py` |
| Machine: events | `EVENT_MESH_API_KEY` (dedicated; a leaked webhook secret does not open `/diagnose`) | Same | ✅ `packages/core/src/app/main.py::verify_event_mesh_api_key` |
| Administrator | `ADMIN_API_KEY` on `/admin/*` | Same | ✅ `packages/core/src/app/admin/security.py::verify_admin_key` |
| Metrics scraper | Optional bearer `METRICS_TOKEN` on `/metrics` | Same | ✅ `packages/core/src/app/metrics.py` |
| Service identities (outbound) | OAuth2 client credentials per connector (token cache until `expires_in − 60 s`), Basic for ServiceNow/PO, LLM keys from registry | Env or Fernet-encrypted registry | ✅ `packages/core/src/app/connectors/base.py` (`_TokenCache`) |

**No silent open mode.** In development, missing keys produce ephemeral keys and a warning. With `REQUIRE_AUTH=true` (set in the Kyma ConfigMap), the process refuses to start without explicit keys (DA-18). Web login with no configured users is closed, not open (DA-54).

**Session hardening.** Revocation per session and per user (disabling a user revokes all sessions) and brute-force counters are Redis-backed, with a per-process fallback (`packages/core/src/app/auth_guard.py`).

## 10.3 Authorization

IIC uses **surface-scoped authorization**, not user roles. REST and MCP share the API key. A2A, webhook events and admin use their own credentials.

| Capability | REST key / session | A2A key | Event key | Admin key |
|---|---|---|---|---|
| Diagnose (`/diagnose`, async) | ✅ | — | — | — |
| Review / verify incidents | ✅ | — | — | — |
| A2A `message/send`, `tasks/get` | — | ✅ | — | — |
| Event ingestion | — | — | ✅ | — |
| MCP tools | ✅ (API key) | — | — | — |
| Model registry, credentials, users, systems, reports | — | — | — | ✅ |

Coverage: `tests/test_rbac.py` and `tests/test_rbac_comprehensive.py` (DA-91) exercise protected routes and wrong-credential cases in their test matrices.

**Tool-level authorization (agents).** `packages/core/src/app/mcp/policy.py::enforce` checks every MCP call against the YAML capability contract (`risk_level`, `destructive`, `scopes_required`, `approval_required`, `data_sensitivity`). Tools that are not registered are denied (DA-27/63).

**Gaps.** ⚠️ There are no per-user roles in the web UI: every active user can diagnose, review and verify. MCP has no scope granularity per key. OIDC/SAML (IAS/XSUAA, Entra ID) is not integrated, and `tenant_id` is persisted, but row-level isolation is not enforced (DA-79/IIC-AUD-208).

## 10.4 Secrets management

| Secret | Where it lives | Protection |
|---|---|---|
| API/A2A/Event/Admin keys, session secret, Redis/DB passwords | `.env` (dev), K8s `Secret` (Kyma) — `deploy/kyma/secret.example.yaml` is a template; the real `secret.yaml` is git-ignored | Never committed; gitleaks in pre-commit and CI |
| LLM provider keys | `llm_credentials.encrypted_key` (Fernet), API returns masked values only | `LLM_CREDENTIALS_MASTER_KEY` in env (DA-47) |
| Incident evidence | `incidents.evidence_json` (Fernet) | Startup refuses to run with `DATABASE_URL` but no master key (DA-60) |
| Connector credentials | Env / K8s Secret | — |

**Findings.** ⚠️
- `llm_runtime_config` has a `llm_credentials_master_key` column (`packages/core/src/app/admin/models.py`). If populated, the encryption key would sit in the same database as the ciphertext it protects, which defeats envelope encryption. Recommendation: drop the column, or keep it null and enforce that with a check constraint. The master key belongs in an external KMS or secret store (BTP Credential Store, Vault, cloud KMS).
- Audit IIC-AUD-204: history was purged on 2026-10-21 (filter-repo + force-push of all branches and tags); a bare clone of the remote scans clean. GitHub-managed `refs/pull/4..8/head` refs from merged PRs still point to old commits and cannot be updated by push; the maintainer accepted this residual risk on 2026-10-21 pending GitHub Support. CI now scans the tree and the full history.
- Defaults: `47a6fbc` replaced public default passwords with `changeme_*` placeholders (IIC-AUD-303); the final fix uses `${VAR:-REQUIRED_SET_IN_ENV}`. Compose interpolates a known sentinel and authentication fails instead of starting with a real working password.

## 10.5 Data protection

Covered in detail in chapter 08 §8.5. Summary of controls: input length limits; PII redaction (e-mail, CPF/CNPJ, IDoc numbers, bearer tokens, passwords in JSON/YAML/ENV/XML, invisible characters) before prompts, traces, Neo4j, persisted descriptions and checkpoints; Fernet at rest; read-only DB role for Grafana. The NER-based detector (DA-80) is not yet in the data path (IIC-AUD-206).

## 10.6 Network and API security

| Control | Implementation | Evidence |
|---|---|---|
| Local exposure | All Compose ports bound to `127.0.0.1` | `docker-compose.yml` |
| HTTP hardening | CSP (`script-src 'self'`), `X-Frame-Options: DENY` and related headers on HTML responses; API docs can be disabled (`EXPOSE_API_DOCS=false` in Kyma) | `packages/core/src/app/main.py` |
| Proxy trust | `FORWARDED_ALLOW_IPS` restricted to cluster ranges; rate-limit identity prefers API key over IP | `deploy/kyma/configmap.yaml`, `packages/core/src/app/rate_limit.py` |
| Outbound safety | Identifier charset validation before building URLs; `defusedxml` for remote `$metadata` | `packages/core/src/app/connectors/base.py::validate_identifier_charset`; DA-52 |
| Container | Non-root (`uid 1000`), `allowPrivilegeEscalation: false`, `capabilities: drop ALL`, seccomp profile | `deploy/kyma/deployment.yaml`; 📏 k3d run |
| Ingress | APIRule `noop` (authentication in the app). ⚠️ No gateway-level JWT/mTLS; `readOnlyRootFilesystem: false`; no `NetworkPolicy` | `deploy/kyma/apirule.yaml` |
| Transport to brokers | AMQP 1.0 over TLS (`_ssl_domain`) | `packages/core/src/app/events/amqp_consumer.py` |

## 10.7 AI security

Covered in chapter 09 §9.8. The security-relevant design choices are: **no write tools** (prompt injection cannot become an operational action); **real-origin sovereignty** (a provider cannot be relabelled to bypass policy); **web egress off by default**; **untrusted content delimited and sanitised** wherever it enters a prompt.

## 10.8 Audit and accountability

| What is recorded | Where |
|---|---|
| Each diagnosis: inputs (redacted), sources, model, prompt version and digest, provider, cost, latency, escalation, sensitivity | `incidents` |
| Human decisions: review action, reviewer, timestamp; verification result and verified root cause | `incidents.verified_*`, HITL fields, Neo4j `VERIFIED_AS` |
| Routing decisions (eligible/rejected providers and reasons) | `RoutingDecision`, `GET /llm/policy`, `/admin/api/routing/preview` |
| Contract history | `system_contracts` (append-only by trigger) |
| LLM usage and cost | `llm_usage`, `llm_budget_ledger` |
| Compliance export | `/admin/reports/compliance/export?format=pdf|xlsx` (DA-89) |

ISO 27001 / SOC 2 control mapping exists as documentation (`docs/governance/GRM_MAPPING.md`, `docs/governance/GRM_CHECKLIST.md`, `docs/governance/GRM_AUDIT.md`, DA-90). It is **a mapping, not a certification**. ⚠️

## 10.9 Security testing and scanning

| Layer | Tool / test | Where |
|---|---|---|
| Secrets | gitleaks (pre-commit + CI, working tree only) | `.pre-commit-config.yaml`, `.github/workflows/tests.yml` |
| SAST | bandit `-ll` (0 High/Medium, 15 Low at R5) | CI `security` job |
| Dependencies (SCA) | `pip-audit` on the lock | CI `security` job; IIC-AUD-203 closed (`certifi 2026.10.19`, `pillow 13.0.0` via override) |
| Auth / RBAC | `tests/test_auth.py`, `tests/test_rbac.py`, `tests/test_rbac_comprehensive.py` | CI |
| Injection / web egress | `tests/test_web_search_injection.py`, `tests/test_web_search_tool_guardrails.py` | CI |
| Sovereignty | `tests/test_llm_gateway.py` | CI |
| Redaction / crypto | `tests/test_redaction.py`, `tests/test_evidence_crypto.py` | CI |
| DAST | — | ⚠️ Gap (OWASP ZAP baseline against the Compose stack is a quick win) |
| Container image scan | — | ⚠️ Gap (Trivy/Grype on the built image) |

## 10.10 Open security findings (prioritised)

| # | Finding | Severity | Recommendation |
|---|---|---|---|
| S1 | History purged 2026-10-21; residual GitHub-managed `refs/pull/*` from merged PRs (IIC-AUD-204) | High (residual accepted 2026-10-21) | GitHub Support purge; rotate affected credentials; CI scans tree + full history |
| S2 | `llm_credentials_master_key` column in `llm_runtime_config` | High (design) | Remove; master key only from external secret store |
| S3 | Known CVEs in locked dependencies (IIC-AUD-203) | Closed | `certifi 2026.10.19`; `pillow 13.0.0` via override; keep `pip-audit` |
| S4 | Gateway-level auth absent (APIRule `noop`) | Medium | APIRule v2 with JWT (IAS/XSUAA); keep app keys as second factor for machines |
| S5 | No user roles; no IdP federation | Medium | OIDC login; roles `analyst`, `reviewer`, `admin` |
| S6 | `tenant_id` persisted but isolation not fail-closed (IIC-AUD-208/DA-79) | Medium | Enforce row-level isolation or remove from the public contract |
| S7 | NER PII detection not wired (IIC-AUD-206) | Low–Medium | Wire into `sanitize_untrusted_input` or delete the dead code |
| S8 | Kyma worker passes the Redis password on the command line; no probes (IIC-AUD-314) | Low | Use env/secret file; add probes |
| S9 | No DAST, no image scan, `readOnlyRootFilesystem: false`, no `NetworkPolicy` | Low | Add to the pipeline and manifests |

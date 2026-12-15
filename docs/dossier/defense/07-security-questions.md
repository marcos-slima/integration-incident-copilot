# Level 7 — Security Questions

## Q7.1 — How do you protect sensitive incident data?

**Short answer.** Confidential by default. Untagged text is treated as confidential, and real connector data always is. Confidential data reaches only local models, or (in `cloud_with_dlp` mode) cloud origins explicitly allowlisted **by real URL**, after redaction. If no eligible provider exists, the request fails with a policy violation instead of leaking. PII is redacted before prompts, traces, the graph store and persistence, and evidence is encrypted at rest.

**Deep answer: why "real origin" matters.** The label `openai` might be OpenAI or a corporate gateway. Deciding on the label was a loophole, and an unknown mode used to fail open. Now the gateway resolves the actual endpoint, an empty allowlist denies, and the decision happens **before** the client is instantiated (DA-43).

**Trade-offs.** Some requests fail rather than degrade to an ineligible provider.

**Evidence.** `tests/test_llm_gateway.py::test_confidential_data_never_reaches_cloud_even_when_local_configured_as_primary`; `GET /llm/policy`; ADR-013.

---

## Q7.2 — How is authorization implemented?

**Short answer.** Each key opens exactly one surface:
- REST/MCP API key.
- A2A key.
- Event Mesh key.
- Admin key.

Humans log in with an HMAC-signed `HttpOnly`/`SameSite=Strict` cookie, accepted by the REST handlers that declare the session-or-API-key dependency, including diagnosis, review and verification. Agent tools are authorised against YAML capability contracts, deny by default. A test matrix asserts that every endpoint rejects the wrong credential.

**Self-critique.** There are no user roles yet (analyst, reviewer, admin) and no IdP federation. For an enterprise pilot: OIDC (IAS/Entra), roles, and JWT at the APIRule.

**Evidence.** `tests/test_rbac_comprehensive.py`; ADR-014; `packages/core/src/app/mcp/policy.py::enforce`.

---

## Q7.3 — How are secrets managed?

**Short answer.** `.env` in development and a Kubernetes Secret in Kyma; only a template is versioned. LLM provider keys live in the registry, Fernet-encrypted, and the API returns them masked. gitleaks runs in pre-commit and CI.

**Self-critique, said before they find it:**
- The history was purged on 2026-10-21 and CI scans tree + full history (IIC-AUD-204). Residual GitHub-managed `refs/pull/*` from merged PRs still point to old commits; the maintainer accepted this risk on 2026-10-21 pending GitHub Support. Rotation of any real credentials is still required.
- The master key belongs in an external secret store or KMS.

**Evidence.** ch. 10 §10.4; findings S1/S2.

---

## Q7.4 — How do you protect the AI layer?

**Short answer.** By structure first, then filters:
- No write tools.
- Connectors are called by code, not by the model.
- Web egress is off by default and restricted to approved sites per interface.
- Untrusted content is sanitised and delimited.
- Confidence is bounded and cited sources verified.
- Every LLM call passes through one gateway with policy, budget and audit.

---

## Q7.5 — What would a penetration tester find first?

**Short answer.** Probably:
1. API-key-only authentication at the edge; the APIRule is `noop`, with no gateway JWT or mTLS.
2. Secrets in git history.
3. No DAST or image scanning in the pipeline.
4. `readOnlyRootFilesystem: false` and no `NetworkPolicy`.

These are all in the prioritised findings list with fixes.

**Evidence.** ch. 10 §10.10.

---

## Q7.6 — Is it compliant (ISO 27001, SOC 2, LGPD/GDPR)?

**Short answer.** It's **designed for** compliance, not certified. There's a control mapping and checklist for ISO 27001 and SOC 2, a compliance export, data minimisation (redaction), encryption, provenance and an audit trail. For LGPD/GDPR, the relevant properties are local processing, no PII in prompts or traces, and a pending retention policy. Certification is an organisational process; the architecture supports it.

**Evidence.** `docs/governance/GRM_MAPPING.md`, `docs/governance/GRM_CHECKLIST.md`; DA-89/90.

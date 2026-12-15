# ADR-013 — Security: Confidential by Default, Sovereignty by Real Origin, Fail-Closed Policies, Encryption at Rest

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-26, DA-27, DA-30, DA-39, DA-43, DA-47, DA-60, DA-69 (redacting checkpointer), DA-71 | ADR-006, ADR-011, ADR-014 |

## Context

Integration incidents carry production data: payloads, personal data, credentials in logs. Two gaps were found and closed:

- The original hybrid setup (local primary, cloud fallback) would have sent real production SAP data to a public cloud the moment Ollama went down (DA-26).
- The policy trusted provider **labels**: `openai` might be OpenAI or a corporate gateway, and an unknown mode **failed open** (DA-43).

## Decision

1. **Sensitivity:** untagged text is `confidential` by default. Real connector data ⇒ confidential. A client may only **raise** sensitivity.
2. **Sovereignty by real origin:** the gateway resolves the provider's actual URL. Confidential data goes only to local origins, or (in `cloud_with_dlp`) to explicitly allowlisted origins after redaction. An empty allowlist or an unknown mode **denies**. A deny happens **before** the client is instantiated, and raises `PolicyViolationError`.
3. **Deny by default** for capabilities (ADR-011), authentication (ADR-014) and web egress.
4. **Redaction** before prompts, traces, Neo4j, persisted descriptions and checkpoints.
5. **Encryption at rest** (Fernet) for credentials and evidence. Startup fails if the master key is missing while a DB is configured.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Confidential-by-default, origin-based, fail-closed | Chosen |
| B | Label-based routing (trust provider name) | Rejected in DA-43 |
| C | Public-by-default with opt-in confidentiality | Dossier analysis; unsafe default |
| D | Local-only, never cloud | Too restrictive for customers with contracted Azure OpenAI |
| E | Rely on provider DPAs/contracts only | Dossier analysis; not a technical control |

## Evaluation Criteria

Probability of accidental egress · Auditability of the effective policy · Compatibility with customers' existing cloud contracts · Default safety · Operational clarity of failures.

## Selected Option

**A.**

## Rationale

- The most dangerous failure in data governance is a **silent** one. Fail-closed turns misconfiguration into a visible error instead of a leak.
- Deciding on the real origin closes the relabelling loophole and lets corporate gateways be allowlisted precisely.
- `GET /llm/policy` makes the effective policy auditable without reading code.

## Trade-offs

| Gained | Given up |
|---|---|
| No silent egress | Some requests fail when no eligible provider exists |
| Precise allowlisting | Configuration effort (allowlist per deployment) |
| Encrypted sensitive data | Key management responsibility |

## Consequences

- In Kyma (`cloud_with_dlp` + Azure allowlist), most traffic goes to Azure OpenAI rather than the primary `gpt-4o-mini`. Model evaluation must target what actually serves.
- `cloud_with_dlp` relies on redaction quality; NER detection is not yet wired (IIC-AUD-206).

## Risks

- History purged 2026-10-21; residual GitHub-managed `refs/pull/*` accepted (IIC-AUD-204); `llm_credentials_master_key` column (TD-14); CVEs closed (IIC-AUD-203).
- Regex redaction can miss unseen PII formats.

## Evidence

- ✅ `packages/core/src/app/llm/gateway.py::classify_sensitivity`, `packages/core/src/app/llm/gateway.py::describe_effective_policy`, `packages/core/src/app/llm/gateway.py::PolicyViolationError`, `packages/core/src/app/llm/routing.py::sovereignty_decision`
- ✅ `packages/core/src/app/redaction.py::redact_pii_text`, `packages/core/src/app/redaction.py::redact_pii_deep`, `packages/core/src/app/admin/crypto.py`
- ✅ `tests/test_llm_gateway.py` (confidential never reaches cloud; policy violation when only cloud), `tests/test_llm_governance.py`, `tests/test_redaction.py`, `tests/test_evidence_crypto.py`

## Revisit Criteria

- Customer requires certified DLP → integrate a DLP service and wire NER (or replace regex).
- External KMS available (BTP Credential Store, Vault, cloud KMS) → envelope encryption, drop the master-key column.
- Regulatory scope changes (e.g. EU AI Act obligations for the deployment context) → extend the audit trail and disclosure.

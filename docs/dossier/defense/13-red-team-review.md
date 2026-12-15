# Red Team Architecture Review

> **Review note.** Historical assessment at its stated baseline. See the [review register](../REVISAO.md) for current evidence and follow-up.

**Roles assumed:** Principal Architect, CTO, Security Architect and AI Architect, each trying to find problems.

**Baseline:** `cde10c9` (2026-10-21). Uncommitted fixes in the working tree at writing time are marked **(fix in progress)**.

**Format:** Finding → Severity → Why it matters → Evidence → Recommendation → Expected interview question.

Severity: **Critical** (blocks any production use) · **High** (must fix before a pilot) · **Medium** (fix during the pilot) · **Low** (backlog).

## Summary

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | — |
| High | 5 | RT-01 … RT-05 |
| Medium | 10 | RT-06 … RT-15 |
| Low | 7 | RT-16 … RT-22 |

## High

### RT-01 — Secret-like values in public git history; CI scans only the working tree
- **Why it matters:** A public repository with recoverable credentials is an immediate exposure, and it would end a security review.
- **Evidence:** Audit IIC-AUD-204; history purged on 2026-10-21, branches/tags scan clean, CI now scans tree + full history. Residual GitHub-managed `refs/pull/4..8/head` accepted by the maintainer on 2026-10-21.
- **Recommendation:** Rotate every affected credential; ask GitHub Support to purge the residual `refs/pull/*`; enable GitHub push protection. Done: history purge and full-history CI scan (2026-10-21).
- **Expected question:** Q7.3 "How are secrets managed?"

### RT-02 — Encryption master key design
- **Why it matters:** Fernet protects credentials and evidence, but the master key comes from an env var, and `llm_runtime_config` has a `llm_credentials_master_key` column. If ever populated, key and ciphertext would sit in the same database.
- **Evidence:** `packages/core/src/app/admin/models.py` (`llm_runtime_config` columns); ch. 10 §10.4.
- **Recommendation:** Drop the column (migration) or enforce NULL with a check constraint; source the key from a KMS or secret store (BTP Credential Store, Vault, cloud KMS) using envelope encryption; document key rotation.
- **Expected question:** Q6.6, Q11.7.

### RT-03 — Production model not evaluated
- **Why it matters:** All measured quality refers to the local model. Kyma uses `gpt-4o-mini`, and with confidential-by-default policy most traffic actually goes to Azure OpenAI. Quality in the intended production is unknown.
- **Evidence:** Gate `deployed_model_evaluated` WARN; `deploy/kyma/configmap.yaml`.
- **Recommendation:** Run the promptfoo suite against the Azure deployment that actually serves; make the gate FAIL for production tags.
- **Expected question:** Q5.1.

### RT-04 — No backups, retention or DR
- **Why it matters:** Operational records (incidents, verifications, usage) are the audit trail and the future training and calibration data. Losing them loses the product's learning loop.
- **Evidence:** ch. 08 §8.6; ch. 16 §16.5.
- **Recommendation:** Managed Postgres with PITR; retention job; DR restore drill; Qdrant snapshot for the floor tier.
- **Expected question:** Q9.8.

### RT-05 — No alerting; no recorded load test
- **Why it matters:** Without alerts a production degradation is found by users. Without a load test, capacity claims are derived, not measured.
- **Evidence:** ch. 14 §14.7; ch. 15 (honesty note).
- **Recommendation:** PrometheusRule set (readiness, fallback spike, circuit open, budget exceeded, SLO burn, queue backlog); recorded k3d load and spike tests.
- **Expected question:** Q11.6.

## Medium

| ID | Finding | Why it matters | Evidence | Recommendation | Question |
|---|---|---|---|---|---|
| RT-06 | **Dead or unwired features**: NER validator (DA-80), ontology node (fix in progress, now disconnected), rollback tables (DA-82), DA-86 "rollback" without RAG effect | Over-engineering; a false sense of capability; reviewers find it fast | IIC-AUD-205/206/304 | Definition of done = "on the real path + validated"; wire or delete | Q11.5 |
| RT-07 | `tenant_id` persisted but isolation not fail-closed | Contract still promises isolation that isn't enforced | IIC-AUD-208/DA-79 | Implement row-level isolation or remove from the public model | Q7.2 |
| RT-08 | No roles, no IdP federation; APIRule `noop` | Enterprise access control expectation | ch. 10 §10.3 | OIDC + roles; APIRule v2 JWT | Q7.2, Q7.5 |
| RT-09 | Escalation thresholds and reference threshold uncalibrated; reference threshold tied to `nomic-embed-text` while Kyma uses fastembed | HITL precision and fallback behaviour differ from what was measured | TD-07, TD-08 | Calibrate on verified incidents; re-measure per embedding backend | Q11.7 |
| RT-10 | Retrieval benchmark saturated (15 docs, n=90 not significant) | Cannot validate future retrieval or model changes | `docs/RERANKER_BENCHMARK.md` | Harder evaluation set; grow the curated corpus | Q11.12 |
| RT-11 | Single worker; local inference host is a SPOF | Throughput and availability limits | ch. 16 §16.4 | KEDA on queue depth; second inference node or managed endpoint | Q9.1 |
| RT-12 | Dependency hygiene: known CVEs (IIC-AUD-203), loose floors (`mcp>=1.9.0`, IIC-AUD-307) | Supply-chain exposure; fresh installs can break | Audit R4/R5 | **Fixed:** `mcp>=2.0,<3`; `certifi 2026.10.19`; `pillow 13.0.0` via override (fastembed only uses Pillow for image models). `pip-audit`/`bandit` remain green | Q8.1 |
| RT-13 | Watchdog cannot cancel a hung LLM call | A stuck call holds a bulkhead slot | TD-05 | Async gateway with cancellable clients | Q9.4 |
| RT-14 | Documentation drift in prose: `docs/SECURITY.md` STRIDE table, TCO doc, README test metrics, EN translations | Reviewers check prose against code; one wrong statement taints the rest | IIC-AUD-207/211/214; ch. 10 note | Correct the docs; extend gates to known-claims tables | Q8.3 |
| RT-15 | No W3C trace context; plain-text logs without correlation id | Integration incidents cross systems; traces stop at IIC | ch. 14 §14.1/§14.3 | OTel instrumentation; JSON logs with `incident_id`/`trace_id` | Q4.4 |

## Low

| ID | Finding | Recommendation |
|---|---|---|
| RT-16 | Non-monotonic tags (`v2.0.x` before `v1.4.0`) | Delete or annotate stray tags |
| RT-17 | No image push, SBOM, signing; CD manual | GHCR + syft + cosign on tags |
| RT-18 | No DAST or image scan; `readOnlyRootFilesystem: false`; no `NetworkPolicy` | ZAP baseline, Trivy, tighten manifests |
| RT-19 | Kyma worker: Redis password on the command line, no probes (IIC-AUD-314) | Env/secret file; liveness probe |
| RT-20 | Gate hermeticity needs `.git` (IIC-AUD-309); AMQP test fails without SSL-enabled proton (IIC-AUD-310) | Fix in progress (AMQP test); `root`-aware gate |
| RT-21 | mypy covers 9 modules; no import-layer contract (IIC-AUD-316) | Expand mypy + import-linter in CI |
| RT-22 | Flat default price (USD 0.01/1K) for cloud models without registry prices | Load real prices; warn when defaults are used |

## Over- vs under-engineering verdict

| Area | Verdict | Reason |
|---|---|---|
| AI governance (gateway, policy, sovereignty, budget, failure taxonomy) | Right-sized for the stated constraints | Each piece closes a recorded gap |
| Quality gates (23) | Slightly heavy, justified | Single maintainer + AI agents; each gate fixes a drift that happened |
| Ontology / SKOS / Neo4j | Over-engineered for current data | No verified data to exploit yet; keep opt-in or remove |
| Five API surfaces | Justified | Thin adapters, one pipeline |
| Operations (alerts, backups, DR, CD) | Under-engineered | Built for development; needs a pilot-readiness sprint |
| Identity and tenancy | Under-engineered for enterprise | Fine for a pilot with one customer and a small user base |

## Decisions without enough evidence

| Decision | Missing evidence |
|---|---|
| SAP persona beats generic persona on SAP cases | No comparative evaluation (DA-22 limitation 3) |
| Escalation thresholds 0.45 / 0.62 | No calibration dataset |
| Business value (MTTR) | No pilot |
| Capacity at 10× | No load test |
| Kyma readiness | No real cluster run |

# 21 — Architecture Traceability Matrix

> **Review note.** Evidence columns keep the date or environment of the measured result. The shared implementation is inspected in this branch’s compatibility snapshot. [Technical traceability](../TRACEABILITY.md).

Each row traces one capability from the business need to its runtime evidence. **Runtime evidence** is something produced by running the system (a test run against the real graph or services, a k3d run, a benchmark), not a reading of the code. "—" means none exists yet.

| # | Business requirement | Functional requirement | Decision (DA) | Component | Technology | Code | Test | Deployment | Runtime evidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | BO-1 Faster diagnosis of known errors | FR-05 Deterministic answers | DA-33, DA-61 | Rule engine | Python regex, rdflib/SKOS | `packages/core/src/app/agent/rules.py::match_known_error` | `tests/test_casos_de_uso.py::test_uc01_idoc_51_resolvido_pelo_rule_engine` | All profiles (`RULE_ENGINE_ENABLED=true`) | 📏 k3d: IDoc 51 → `rule_engine:sap_idoc_status_51` |
| 2 | BO-1 Facts without manual log-on | FR-03 Connector facts | DA-59, DA-34, DA-56 | Connector layer | httpx, OAuth2, pyrfc | `packages/core/src/app/connectors/__init__.py::get_connector` | `tests/test_connectors.py` (cassettes) | Env var per connector | 📏 Live: ServiceNow PDI, Salesforce DE, CAP BTP Trial, RFC logon |
| 3 | BO-5 Reuse knowledge | FR-04 Hybrid retrieval + rerank | DA-1, DA-17, DA-25, DA-29, DA-42 | Retriever | Qdrant (dense + BM25, RRF), cross-encoder | `packages/core/src/app/rag/retriever.py::retrieve` | CI `rag-quality` (`pytest -m rag_quality`) | Qdrant service | 📏 Reranker benchmark n=90; k3d: 70 points indexed |
| 4 | BO-2 Trustworthy answers | FR-07 Evidence + two confidences | DA-15, DA-16, DA-25 | Trust layer | Pydantic | `packages/core/src/app/agent/nodes.py::_assemble_evidence` | `tests/test_evidence.py` | All | 📏 UC-02: evidence 0.88, diagnosis ≈ 0.70 |
| 5 | BO-2 No invented sources | FR-07 Cited-source verification | DA-3 | Guardrails | Python | `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails` | `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada` | All | 📏 promptfoo guardrail cases 17/17 |
| 6 | BO-2 Humans decide on weak evidence | FR-08 Escalation + HITL | DA-44, DA-75 | Escalation, HITL | LangGraph `interrupt`, PostgresSaver | `packages/core/src/app/agent/escalation.py::compute_escalation_signal` | `tests/test_hitl.py`, `tests/test_escalation.py` | `CHECKPOINTING_ENABLED` (opt-in) | Empirical run 2026-09-28 (DA-44 docstring); — in production |
| 7 | BO-4 Protect confidential data | NFR-08 Sovereignty | DA-26, DA-39, DA-43 | AI Gateway | Policy engine | `packages/core/src/app/llm/gateway.py::classify_sensitivity` | `tests/test_llm_gateway.py` | Kyma: `cloud_with_dlp` + allowlist | `GET /llm/policy` shows the effective policy; 📏 k3d run with `strict` |
| 8 | BO-4 No PII in prompts/traces | NFR-09 Redaction | DA-30, DA-69 | Redaction | Regex | `packages/core/src/app/redaction.py::redact_pii_text` | `tests/test_redaction.py` | All | — (no production traces yet) |
| 9 | BO-4 Secrets/evidence at rest | NFR-10 Encryption | DA-47, DA-60 | Crypto | Fernet | `packages/core/src/app/admin/crypto.py` | `tests/test_evidence_crypto.py`, `tests/test_admin_crypto.py` | Requires master key | Startup refuses without key (code path) |
| 10 | BO-3 Run without SAP AI Core | NFR-16 Portability + provider choice | DA-20, DA-45, DA-92 | LLM factory/gateway | Ollama, OpenAI, Azure OpenAI | `packages/core/src/app/llm/factory.py::invoke_with_hybrid_fallback` | `tests/test_llm_factory.py`, `tests/test_determinism_cross_provider.py` | Compose (Ollama), Kyma (cloud) | 📏 k3d: `llm_provider_used: ollama` on a Salesforce case |
| 11 | BO-6 Integrate with ops tooling | FR-10 CloudEvents + AMQP 1.0 | DA-23, DA-32, DA-40 | Events | FastAPI, qpid-proton, RQ, Redis | `packages/core/src/app/events/consumer.py::handle_incident_event_async` | `tests/test_casos_de_uso.py::test_uc07_webhook_cloudevents`, `tests/test_idempotency.py`, `tests/test_amqp_consumer.py` | Worker deployment | — (no real broker run) |
| 12 | BO-6 Agent ecosystems | FR-10 MCP + A2A | DA-14, DA-19, DA-27, DA-63 | MCP server, A2A, policy | mcp SDK v2, JSON-RPC | `packages/core/src/app/mcp/policy.py::enforce` | `tests/test_mcp.py`, `tests/test_mcp_policy.py`, `tests/test_a2a.py` | Same API image | — |
| 13 | BO-1 Prevent breakage | FR-12 Contract drift | DA-52 | Contracts | defusedxml, Postgres trigger | `packages/core/src/app/contracts/diff.py::diff_contracts` | `tests/test_contracts_e2e.py` (real Postgres) | CLI observation; scheduling pending validation | 📏 CI `migrations_and_dashboards` (schema) |
| 14 | BO-5 Learn from verified causes | FR-11 Verification | DA-28, DA-50 | Graph store, recorder | Neo4j, Postgres | `packages/core/src/app/rag/graph_store.py::verify_incident` | `tests/test_graph_store.py`, CI `neo4j-smoke` | `GRAPH_RAG_ENABLED` (opt-in) | 📏 CI Neo4j smoke |
| 15 | Auditability | FR-09 Provenance | DA-53 | Recorder, prompts | SQLAlchemy, PromptSpec | `packages/core/src/app/services/incident_recorder.py::record_incident` | `tests/test_incident_recorder.py`, gate `prompt_digest_measured` | Requires `DATABASE_URL` | 📏 Gate PASS on 2026-10-21 |
| 16 | Cost control | NFR-17 Budget + metering | DA-48, DA-67, DA-70 | Budget, metering | tiktoken `cl100k_base`, Prometheus | `packages/core/src/app/llm/budget.py` | `tests/test_budget_ledger.py`, `tests/test_metrics_finops.py` | All | — (no cloud spend recorded) |
| 17 | Availability | NFR-01 Degradation | DA-21, DA-41, DA-65 | Retriever, circuit breaker | Redis | `packages/core/src/app/circuit_breaker.py` | `tests/test_da65_rag_degradation.py`, | Redis for multi-replica | — (no chaos run) |
| 18 | Scalability | NFR-05 Horizontal scale | DA-24, DA-41 | Kyma bundle | K8s HPA | `deploy/kyma/hpa.yaml` | `tests/test_kyma_manifests.py` | Kyma / k3d | 📏 k3d HPA 1→2 replicas at 398 %/70 % CPU |
| 19 | Maintainability | NFR-14 Docs tested | DA-51 | Quality gates | Python | `packages/core/src/app/evaluation/gates.py` | `tests/test_quality_gate.py` | CI `quality.yml` | 📏 23 gates, 0 FAIL, 2 WARN (2026-10-21) |
| 20 | Security | NFR-07 Auth per surface | DA-18, DA-54, DA-91 | Auth | compare_digest, PBKDF2, HMAC cookies | `packages/core/src/app/auth_guard.py::check_key` | `tests/test_rbac_comprehensive.py` | `REQUIRE_AUTH=true` in Kyma | 📏 k3d: `/diagnose` without key → 401 |

## 21.1 Coverage of the matrix

| Evidence level | Rows |
|---|---|
| Code + test + runtime evidence | 1, 2, 3, 4, 5, 7, 10, 13, 14, 15, 18, 19, 20 |
| Code + test, no runtime evidence | 6, 8, 9, 11, 12, 16, 17 |

The rows without runtime evidence are exactly the ones the near-term roadmap targets: a broker run, production traces, chaos tests and cloud spend. The matrix is the checklist for turning ⚠️ into 📏.

# 03 — Problem & Requirements

## 3.1 Problem statement

> *An integration incident arrives with a vague description ("IDoc stuck", "sync to SAP failed"). The analyst has to work out which system holds the facts, fetch them, recall or search for the known fix, and decide whether the explanation can be trusted. All of this happens across vendors, under time pressure, often with production data that must not leave the company.*

| Aspect | Situation before IIC |
|---|---|
| **Process** | Manual triage: read the ticket, log on to the message monitor (CPI, PO, WE02/BD87), search wiki or chat history, ask a senior colleague, apply a fix by trial and error |
| **Impact** | Long MTTR for errors that have known fixes; seniors pulled into routine work; knowledge lost with staff turnover; repeated incidents treated as new |
| **Existing AI options** | SAP-native AI assumes BTP + SAP AI Core (cost, licensing, an S/4/cloud prerequisite). Generic chat assistants have no access to system facts and no data-egress control |
| **Limits of generic LLM use** | Hallucinated root causes stated with high confidence; no traceability of sources; production payloads sent to public endpoints |

### Main pains → architectural response

| Pain | Response | Evidence |
|---|---|---|
| Facts are scattered across systems | Connector per system, `fetch(identifier) → ConnectorResult` | ✅ `packages/core/src/app/connectors/base.py::ConnectorResult`; DA-59 |
| Known errors are re-diagnosed | Deterministic rule engine before the LLM | ✅ `packages/core/src/app/agent/rules.py::match_known_error`; DA-33 |
| LLM answers cannot be trusted | Evidence layer, confidence caps, abstention, HITL | ✅ `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails`; DA-15/25/44/75 |
| Production data must not leak | Confidential-by-default sovereignty policy, judged on the real origin | ✅ `packages/core/src/app/llm/gateway.py::classify_sensitivity`; DA-39/43 |
| Knowledge is tribal | Curated RAG corpus, verification loop, SKOS taxonomy | ✅ `data/sample_docs/`, `packages/core/src/app/rag/graph_store.py::verify_incident`, `packages/core/src/app/ontology/error_codes.ttl` |
| Breakage is discovered late | OData contract drift detection | ✅ `packages/core/src/app/contracts/diff.py::diff_contracts`; DA-52 |

## 3.2 Use cases

UC-01 to UC-09 come from `docs/CASOS_DE_USO.md`. Their numbers come from `tests/test_casos_de_uso.py`, which runs the **real graph** with only Qdrant and the LLM replaced. UC-10 to UC-12 were added for this dossier, derived from the code.

| UC | Actor · Trigger | Preconditions | Flow (summary) | Key decision | Result | Exceptions | Test |
|---|---|---|---|---|---|---|---|
| **UC-01** IDoc status 51 via RFC | Analyst · "IDoc stuck" | RFC connector (demo or real) | supervisor `sap` → RFC fetch → rule `sap_idoc_status_51` matches → early return | Rule before LLM; text = description + connector message | `matched_source=rule_engine:…`, `llm_provider_used=rule_engine`, confidence 0.9, prompt fields `null` | Real `BAPI_IDOC_STATUS` never executed against SAP ⚠️ | `test_uc01_idoc_51_resolvido_pelo_rule_engine` |
| **UC-02** ServiceNow incident | ITSM ticket · analyst | ServiceNow connector | supervisor `saas` → fetch → no rule → LLM via gateway → guardrails | Cited source must have been retrieved | `matched_source=servicenow_itsm_alert.md`, model 0.8, diagnosis ≈ 0.70, `grounded` | Unknown id → cap 0.4; invented source → nulled, cap 0.3, `abstained` | `test_uc02_*` (3) |
| **UC-03** Free text, no context | Analyst | None | supervisor `generic` → nothing admitted → LLM → cap 0.3 | Say "I don't know" rather than invent | `diagnosis_confidence=0.0`, `no_context` | Web search fail-closed without an approved source | `test_uc03_*` (2) |
| **UC-04** Rule catalogue | Any | `rule_engine_enabled=true` (default) | Bounded-window regex + negation check | A generic 401 ≠ expired token | Deterministic, zero-cost answer | Negated text → no match | `test_uc04_catalogo_e_negacao` |
| **UC-05** Weak evidence → reference library | Any | Curated hits below threshold | Query `sap_reference_library` at 0.665 → reranker pool | Fallback can be switched off for licensing reasons | Floor-tier evidence, escalation-aware | Missing collection degrades silently; threshold not re-measured ⚠️ | `test_uc05_fallback_da_reference_library` |
| **UC-06** Local LLM down | System | Fallback provider configured | Transport failure → circuit opens → next eligible provider | Confidential data never falls back to a non-allowlisted cloud | Diagnosis continues, or `PolicyViolationError` | Application errors are not masked by fallback | `tests/test_llm_gateway.py` (4) |
| **UC-07** Event Mesh event | Monitor / broker | Event key; Redis for durability | CloudEvents 1.0 → 202 → RQ job (retry 3×) → pipeline | Dedup on `(source, id)` | Duplicate suppression within the configured idempotency boundary | 422 on an invalid envelope; real broker untested ⚠️ | `test_uc07_webhook_cloudevents` |
| **UC-08** GraphRAG history | System | `GRAPH_RAG_ENABLED=true`, Neo4j | `graph_enrich` before diagnosis, `graph_write` after | Only human-verified causes return as fact | History in the prompt with 3 trust levels | Neo4j down → skipped (DA-21) | `test_uc08_graphrag_muda_o_grafo`, `tests/test_graph_store.py` |
| **UC-09** OData breaking drift | Observation CLI | OData URL, Postgres | `$metadata` → normalise → diff → classify | Only `breaking` opens an incident; `unverified` never does | Incident before consumers break | SAP down → `unverified`, baseline untouched | `tests/test_contracts_e2e.py` |
| **UC-10** Human review of weak evidence | Reviewer | Escalation signal true; checkpointing for a real pause | Graph pauses **before** the LLM call (`interrupt`) → `POST /incidents/{id}/review` → `Command(resume)` | No paid LLM call on weak evidence | Approved, edited or rejected diagnosis with reviewer fields | Without checkpointing: pending report with `hitl_request` | `tests/test_hitl.py` |
| **UC-11** Verify real root cause | L3 expert | Existing incident ID or eligible Langfuse trace | Verify route attempts configured SQL, Neo4j and Langfuse effects | Explicit verification and verdict have distinct semantics | Confirmation or feedback reflected in eligible stores | 404 on missing enabled graph record; 400 when no destination records an effect | `tests/test_api.py`, `tests/test_graph_store.py` |
| **UC-12** Agent invocation | MCP/A2A client | Key; capability registered | MCP `diagnose_incident` → `enforce()` → pipeline; A2A `message/send`, `tasks/get` | Unregistered tools denied (fail-closed) | Same `DiagnosisResponse` contract | Unknown JSON-RPC method → −32601 | `tests/test_mcp.py`, `tests/test_mcp_policy.py`, `tests/test_a2a.py` |

## 3.3 Functional requirements

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| FR-01 | Accept incidents with description, logs, payload, interface type, identifier, sensitivity, locale | ✅ Implemented | `packages/core/src/app/models/models.py::IncidentRequest` (bounded field lengths) |
| FR-02 | Classify the incident domain without an LLM | ✅ | `packages/core/src/app/agent/supervisor.py::classify_domain`; DA-22/63 |
| FR-03 | Fetch facts from 10 systems (odata, rfc, servicenow, salesforce, workday, ariba, successfactors, cap, apim, po) | ✅ code; partial live validation | `packages/core/src/app/connectors/__init__.py::get_connector` |
| FR-04 | Retrieve knowledge with hybrid search and a reranker, with reference fallback | ✅ | `packages/core/src/app/rag/retriever.py::retrieve`; DA-17/25/29 |
| FR-05 | Answer known errors deterministically | ✅ | `packages/core/src/app/agent/rules.py::match_known_error`; DA-33/61 |
| FR-06 | Produce a diagnosis (cause, steps, matched source) using a domain persona | ✅ | `packages/core/src/app/agent/prompts.py::persona_for`, `packages/core/src/app/agent/nodes.py::_run_diagnosis_agent` |
| FR-07 | Return evidence with a trust level and two confidences | ✅ | `packages/core/src/app/models/models.py::DiagnosisResponse`, `packages/core/src/app/models/models.py::Evidence` |
| FR-08 | Emit a deterministic escalation signal and support human review | ✅ (interrupt needs `CHECKPOINTING_ENABLED`) | `packages/core/src/app/agent/escalation.py::compute_escalation_signal`; DA-44/75 |
| FR-09 | Persist incidents with provenance (model, prompt version and digest, cost, latency) | ✅ (requires `DATABASE_URL`) | `packages/core/src/app/services/incident_recorder.py::record_incident`; DA-53 |
| FR-10 | Expose REST sync/async, CloudEvents webhook, AMQP 1.0, MCP, A2A | ✅ | `packages/core/src/app/main.py`, `packages/core/src/app/events/`, `packages/core/src/app/mcp/server.py`, `packages/core/src/app/a2a/server.py` |
| FR-11 | Verify diagnoses and feed verified causes back | ✅ | `POST /incidents/{id}/verify`; DA-28/50 |
| FR-12 | Detect OData contract drift and open incidents on breaking change | ✅ | `packages/core/src/app/contracts/`; DA-52 |
| FR-13 | Administer models, credentials, systems, users, web-search sources, knowledge versions | ✅ | `packages/core/src/app/admin/routes.py`; DA-46/47/49/55/57/86 |
| FR-14 | Answer in the requested language (pt-BR, en) | ✅ | `IncidentRequest.locale`; DA-73/74 |
| FR-15 | Export compliance reports (PDF/XLSX) | ✅ | `packages/core/src/app/admin/reports.py`; DA-89 |
| FR-16 | Ontology-aware retrieval and enrichment | ⚠️ Experimental; 301/302/305 fixed in `c641d23`, 304 open | DA-61/62; audit R5 |
| FR-17 | Remediate incidents automatically | ❌ Out of scope by design | No write tools; fail-closed registry prepared (DA-27) |

## 3.4 Non-functional requirements

| ID | Quality | Requirement | Mechanism | Evidence | Status |
|---|---|---|---|---|---|
| NFR-01 | Availability | Diagnosis continues when Qdrant, Neo4j or the LLM degrade | Graceful degradation; hybrid fallback; circuit breakers | DA-20/21/41/65; `tests/test_da65_rag_degradation.py` | ✅ |
| NFR-02 | Readiness | Pods take traffic only when their dependencies are ready | `/health` liveness, `/ready` readiness probing configured services | `packages/core/src/app/main.py` (`/ready`), `deploy/kyma/deployment.yaml` | ✅ 📏 k3d |
| NFR-03 | Performance | Known errors answered without LLM latency | Rule engine short-circuit | UC-01/04 | ✅ |
| NFR-04 | Performance | Bounded LLM time | `diagnosis_timeout_seconds=180`, ReAct recursion limit 8 | `packages/core/src/app/config.py` | ✅ (no SLO measured ⚠️) |
| NFR-05 | Scalability | Horizontal scaling of the stateless API | HPA 2–6 pods; Redis coordination for circuit, idempotency and A2A tasks; API limits remain per process | `deploy/kyma/hpa.yaml`; DA-41 | ✅ 📏 HPA 1→2 on k3d |
| NFR-06 | Concurrency control | Protect the process from overload | Semaphore(4) + ThreadPoolExecutor(4), 503 + `Retry-After` | `packages/core/src/app/agent/graph.py` (`_graph_invoke_semaphore`) | ✅ |
| NFR-07 | Security | Every surface authenticated, keys per surface | 4 distinct keys + session cookie; brute-force guard | DA-18/54; `packages/core/src/app/auth_guard.py` | ✅ |
| NFR-08 | Data protection | Confidential data never reaches non-allowlisted cloud origins | Fail-closed sovereignty by origin | DA-39/43; `tests/test_llm_gateway.py` | ✅ |
| NFR-09 | Data protection | PII never in prompts, traces or checkpoints | Regex redaction; Langfuse mask; redacting checkpointer. The NER validator (DA-80) exists but is **not wired** into the data path, and spaCy is not in the lock (IIC-AUD-206) | DA-30/69 | ✅ regex; ⚠️ NER |
| NFR-10 | Data protection | Sensitive data encrypted at rest | Fernet for credentials and `evidence_json` | DA-47/60 | ✅ |
| NFR-11 | Auditability | Every answer traceable to sources, model and prompt | Evidence list, `prompt_digest`, `trace_id`, routing decision | DA-25/53/66 | ✅ |
| NFR-12 | Determinism | Same input → same deterministic decisions | Rules, supervisor, escalation are code; `seed=42`, `temperature=0` | DA-2/22/44 | ✅ (LLM text remains probabilistic) |
| NFR-13 | Observability | Traces, metrics, dashboards | Langfuse spans; Prometheus metrics; 3 Grafana dashboards | DA-70; `deploy/grafana/` | ✅ |
| NFR-14 | Maintainability | Documentation cannot silently drift from code | Quality gates in the test suite; generated diagrams | DA-51; `tests/test_diagramas.py` | ✅ |
| NFR-15 | Extensibility | Add a connector or skill without touching the core | Registry + 9-surface checklist; YAML skills | DA-59/63 | ✅ |
| NFR-16 | Portability | Runs locally with no external infrastructure | Lazy imports, optional services, in-memory fallbacks | "clone and run" (`README.md` Quickstart) | ✅ |
| NFR-17 | Cost | Budget per diagnosis, real metering | Token budget (`diagnosis_budget_usd=1.00`), usage metadata | DA-48/67 | ✅ |
| NFR-18 | Compliance | Map to ISO 27001 / SOC 2 controls | GRC mapping, checklist, audit guide | DA-90; `docs/GRM_*.md` | 📄 Documented (not certified) |
| NFR-19 | Multi-tenancy | Tenant isolation | `tenant_id` columns on incidents and credentials | migrations 022/023/027 | ✅ `tenant_id` persisted in `incidents.tenant_id` (IIC-AUD-208); ⚠️ row-level isolation still pending (DA-79) |
| NFR-20 | Disaster recovery | RTO/RPO defined | — | — | ⚠️ Gap: no backup/DR design yet |

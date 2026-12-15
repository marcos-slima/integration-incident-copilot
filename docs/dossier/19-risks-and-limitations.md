# 19 — Risks & Limitations

## 19.1 Risk register

Scale: Likelihood (L) and Impact (I) from 1 (low) to 3 (high); score = L × I.

| ID | Risk | L | I | Score | Mitigation in place | Further action |
|---|---|---|---|---|---|---|
| R-01 | Wrong diagnosis acted on by an analyst | 2 | 3 | 6 | Evidence-bounded confidence, cited-source check, HITL on weak evidence, AI warning, no auto-execution | Calibrate thresholds; measure verified accuracy in a pilot |
| R-02 | Confidential data reaches a non-approved provider | 1 | 3 | 3 | Fail-closed sovereignty by real origin; redaction; web egress policy | Wire NER (TD-10); periodic policy tests against the deployed config |
| R-03 | Indirect prompt injection via logs, payloads or documents | 2 | 2 | 4 | Sanitisation, delimiting, read-only tools, guardrails | Red-team corpus in CI; output-side checks |
| R-04 | Production model (cloud) quality unknown | 3 | 2 | 6 | Gate WARN makes it visible | Evaluate the Kyma model before go-live |
| R-05 | Connector behaviour differs in real tenants | 3 | 2 | 6 | Mocks mirror documented APIs; 4 real validations | Tenant validation per connector |
| R-06 | Kyma platform issues (APIRule, Istio, egress) | 2 | 2 | 4 | k3d validation of the same bundle | First real Kyma deploy with a checklist |
| R-07 | Credential exposure (history, master-key column) | 2 | 3 | 6 | History purged 2026-10-21; gitleaks tree + full history; Fernet at rest | Rotation; GitHub Support purge of residual PR refs; external KMS (TD-14/17) |
| R-08 | Cost overrun on cloud LLM | 1 | 2 | 2 | Budget per diagnosis, rule/HITL deflection, metering | Real prices in the registry; monthly alert |
| R-09 | Knowledge base too small or stale | 3 | 2 | 6 | Curated playbooks; verification loop | Content ownership; feed verified causes back into the corpus |
| R-10 | Dependency churn (LangGraph, MCP SDK v2, qpid-proton build) | 2 | 2 | 4 | Lock file, tests | Tighter floors (TD-16), Renovate/Dependabot |
| R-11 | Single maintainer (bus factor 1) | 3 | 2 | 6 | Evidence-based docs, invariants, gates, AGENTS playbook | Second maintainer / partner |
| R-12 | Licensing of the third-party reference library | 2 | 2 | 4 | Disabled in the Kyma profile; not in Git | Licence review per customer |
| R-13 | Over-trust in AI by users | 2 | 3 | 6 | Two explicit confidences, trust levels, AI warning, XAI explanation | Training; UX that requires confirmation for low-confidence answers |

## 19.2 Dependencies

| Dependency | Criticality | Exit option |
|---|---|---|
| LangGraph / LangChain | High (orchestration and model interface) | Graph is small; nodes are plain functions; portable to another orchestrator in days |
| Qdrant | High (retrieval) | pgvector + separate BM25; OpenSearch |
| Ollama / OpenAI / Azure OpenAI | High (inference) | Provider-agnostic gateway; any OpenAI-compatible endpoint, including SAP Generative AI Hub, can be an origin |
| sentence-transformers / torch CPU | Medium (reranker) | Reranker as a remote service |
| Redis + RQ | Medium (scale-out state, async) | Any broker; AEM for events |
| Neo4j, rdflib | Low (opt-in) | Disable |
| Langfuse | Low (observability) | OTel backends |

## 19.3 Model limitations

- LLM output is probabilistic; with `temperature=0` + `seed=42` it is reproducible *per provider build*, not across providers or model versions.
- Confidence values are heuristics, not calibrated probabilities.
- The local model was selected on 17 cases. That is a regression suite, not a statistically powered benchmark.
- Mixed-language input (PT/EN) relies on multilingual embeddings, reranker and model; the evaluation set is mostly PT.
- The rule engine catches only patterns it knows; negation handling is lexical.

## 19.4 Infrastructure limitations

- Local inference is a single workstation-class node.
- Kyma has not been exercised; no database in that profile.
- No backup/DR, alerting, or central logging.
- One worker; async throughput is capped.

## 19.5 Scope limitations (by design)

- **No automated remediation.** IIC recommends; humans act.
- **No detection.** IIC diagnoses incidents raised by others (monitors, ITSM, people). Detection is the job of tools such as Cloud ALM and the CPI monitor.
- **No conversational memory.** Each diagnosis is a transaction.

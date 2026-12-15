# 14 — Observability & Operations

> **Review note.** The metrics route requires the optional dependency, `PROMETHEUS_ENABLED` and a configured Bearer token. Alerts and SLOs in this chapter are examples until provisioned and tested. [Metrics](../../packages/core/src/app/metrics.py) · [Readiness](../../packages/core/src/app/main.py).

IIC observes itself on three planes that answer different questions:

| Plane | Question | Technology |
|---|---|---|
| **Business / operational records** | What incidents happened, how were they diagnosed, at what cost, were they correct? | PostgreSQL `incidents` + Grafana (SQL) |
| **Service metrics** | Is the service healthy, fast and within budget right now? | Prometheus `/metrics` (`iic_*`) |
| **AI traces** | Why did this diagnosis say this? Which node, prompt and score? | Langfuse spans + scores, `trace_id` in the response |

## 14.1 Logs

| Property | Implementation |
|---|---|
| Library | Python `logging`, one logger per module |
| Content policy | Metadata only for events (CloudEvents `source`/`id`/`time`, never `data`); PII redacted before anything reaches a log or trace; escalation logged with `as_log_fields()` (verdict and numbers, no document content) |
| Errors | Unhandled exceptions get an `error_id` that is both logged with the stack trace and returned to the client |
| Security signals | Prompt-injection neutralisation logged as a warning with the field name; failed auth counted per scope and IP |
| ⚠️ Gaps | Logs are plain text (no JSON formatter), there is no correlation-id field on every line, and no central log shipping is configured (on Kyma: telemetry module or SAP Cloud Logging) |

## 14.2 Metrics

*Source: `packages/core/src/app/metrics.py` (enabled with the `prometheus` extra; `/metrics` optionally protected by `METRICS_TOKEN`).*

| Metric | Type | Use |
|---|---|---|
| `iic_diagnosis_total` | Counter | Throughput by domain/outcome |
| `iic_diagnosis_latency_seconds` | Histogram | Latency SLI |
| `iic_diagnosis_verified_total` | Counter | Verification loop activity |
| `iic_rule_engine_hit_total` | Counter | Deflection rate (no LLM) |
| `iic_llm_requests_total`, `iic_llm_tokens_total`, `iic_llm_cost_usd_total` | Counters | FinOps (DA-70) |
| `iic_llm_budget_deviation_ratio`, `iic_llm_budget_exceeded_total` | Gauge / Counter | Estimate vs real cost (DA-67) |
| `iic_llm_fallback_total` | Counter | Failover frequency (primary-provider health) |
| `iic_circuit_breaker_open_total` | Counter | Dependency instability |
| `iic_connector_request_total` | Counter | Connector traffic and failures |
| `iic_pii_detected_total`, `iic_redaction_applied_total`, `iic_sensitive_incident_total` | Counters | Data-protection posture (SOC view) |
| Standard HTTP metrics | Instrumentator | Request rate/latency per route (excludes `/health`, `/ready`, `/metrics`) |

## 14.3 Traces

- Each graph node is wrapped in `observe_span` (a no-op when Langfuse is not configured, so missing telemetry never breaks the pipeline).
- The Langfuse client uses `mask=redact_pii_deep`, so captured state is redacted.
- `model_confidence` and `diagnosis_confidence` are written as Langfuse scores; `/incidents/{id}/verify` can attach a feedback score using the returned `trace_id`.
- ⚠️ No OpenTelemetry/W3C trace context. Traces stop at the IIC boundary and cannot be joined with CPI or ITSM traces.

## 14.4 Dashboards

*Source: `deploy/grafana/dashboards/`, provisioned with a PostgreSQL datasource through a read-only role. The 45 SQL queries are executed in CI against a migrated database (`quality.yml` → `migrations_and_dashboards`).*

| Dashboard | Panels | Audience |
|---|---|---|
| IIC — COI/IOC: Integration Operations | 14 | Integration operations centre: volume, domains, escalation, latency |
| IIC — iPaaS: Connector and Platform Health | 12 | Platform team: connectors, fallbacks, circuit breakers |
| IIC — SOC: Security and Compliance | 10 | Security: sensitivity, PII, redaction, sovereignty |
| IIC — Integrated systems × Incidents | 12 | Owners of each integrated system (correlation DA-50) |

Admin API views complement them: `/admin/metrics/domains` (count, hit@1, latency, cost per domain — DA-87) and `/admin/api/usage`.

## 14.5 Health checks

| Probe | Semantics | Used by |
|---|---|---|
| `GET /health` | Liveness: process up; authenticated callers can inspect connector modes (`real`/`mock`/`misconfigured`) | K8s liveness, compose smoke, UI status view |
| `GET /ready` | Readiness: probes each **configured** dependency (provider-aware: Ollama only if it is the provider) with `INFRA_PROBE_TIMEOUT`; 503 if any is degraded | K8s readiness, rollout gate |

## 14.6 SLIs, SLOs and SLAs

No SLO has been agreed yet; there is no production. The SLIs are instrumented. Proposed starting SLOs for a pilot:

| SLI | Measurement | Proposed SLO | Note |
|---|---|---|---|
| Availability of `/diagnose` | non-5xx / total, excluding 503 capacity rejections with `Retry-After` | 99.5 % monthly | |
| Latency, rule-engine path | `iic_diagnosis_latency_seconds` where provider = rule_engine | p95 < 2 s | Measured qualitatively in UC-01 |
| Latency, LLM path | same, LLM providers | p95 < 60 s (local), < 20 s (cloud) | promptfoo reference: ~22 s average per case, sequential, local model |
| Grounded rate | 1 − `should_escalate` rate | ≥ 70 % | Depends on corpus coverage |
| Verified accuracy | `diagnosis_correct=true` / verified | ≥ 80 % | Needs verification discipline |
| Cost per diagnosis | `cost_usd` p95 | ≤ USD 0.05 (cloud) | Budget cap USD 1.00 is a safety net, not a target |

An SLA is a commercial commitment and is out of scope until there is a hosted offering. ⚠️

## 14.7 Alerting

⚠️ **Gap.** No alert rules are versioned. Minimum recommended set (PrometheusRule):

| Alert | Condition |
|---|---|
| `IICReadinessDegraded` | `/ready` 503 for 5 min on > 50 % of pods |
| `IICLLMFallbackSpike` | `rate(iic_llm_fallback_total[10m])` > baseline × 3 |
| `IICCircuitOpen` | `increase(iic_circuit_breaker_open_total[5m]) > 0` for an LLM provider |
| `IICBudgetExceeded` | `increase(iic_llm_budget_exceeded_total[1h]) > 0` |
| `IICLatencySLOBurn` | Multi-window burn rate on the latency SLO |
| `IICQueueBacklog` | RQ queue length > N for 10 min |

## 14.8 Operating the system

| Need | Where |
|---|---|
| Symptom-based troubleshooting (API won't start, AMQP, Kyma CrashLoop/readiness, Redis/CB, RAG empty, LLM auth/`PolicyViolationError`, web search, frontend 401, image build, Neo4j, containers, k3d, language) | `docs/TROUBLESHOOTING.md` (13 sections) |
| Effective LLM policy | `GET /llm/policy` |
| Routing dry-run for a given request | `/admin/api/routing/preview` |
| Connector modes | `GET /health` |
| Re-index knowledge | `python -m app.rag.ingest --target incidents [--reset]` |
| Contract drift run | `scripts/check_contract_drift.py` |
| Reports | `scripts/generate_reports.py` (compose `reporter` service), compliance export endpoint |

## 14.9 Example: an incident handled end to end

**Incident → Detection → Diagnosis → Copilot analysis → Recommendation → Human decision → Resolution**, using UC-02 (ServiceNow) with its observable signals:

| Step | What happens | Observable |
|---|---|---|
| Incident | Salesforce→S/4 order sync fails; ServiceNow ticket `INC0010001` created | ITSM |
| Detection | ITSM webhook posts a CloudEvent to `/events/incident` | 202 + `job_id`; idempotency key `(source,id)` |
| Diagnosis start | Worker runs `run_diagnosis`; supervisor → `saas` | `iic_diagnosis_total`, Langfuse trace |
| Copilot analysis | ServiceNow connector fetches the ticket; RAG admits `servicenow_itsm_alert.md` (evidence 0.88); no rule → LLM via gateway (policy picks an eligible provider) | Routing decision; `iic_llm_requests_total`, tokens, cost |
| Recommendation | Root cause + steps; `matched_source` verified; `model_confidence` 0.8, `diagnosis_confidence` ≈ 0.70; escalation `grounded` | `incidents` row with provenance |
| Human decision | Analyst applies step 1, confirms the cause | `POST /incidents/{id}/verify` (`correct=true`) |
| Resolution & learning | Ticket closed; verified cause stored (GraphRAG `VERIFIED_AS` if enabled) | `iic_diagnosis_verified_total`; SYSTEMS dashboard |

If the evidence had been weak (e.g. unknown identifier and no curated hit), the flow would branch at *Copilot analysis* to **HITL** (`/incidents/{id}/review`) **before** any paid LLM call.

## 14.10 RCA support for IIC itself

An IIC failure can be reconstructed from the `incidents` row (provider, model, prompt digest, escalation reason, latency, cost), the Langfuse trace (spans per node, scores) and the routing decision (eligible/rejected providers with reasons). That combination is enough for a blameless postmortem on most AI-quality incidents. Infrastructure RCAs still lack central logs. ⚠️

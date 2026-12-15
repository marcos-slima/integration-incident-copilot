# ADR-015 — Observability: Three Planes — SQL Records, Prometheus Metrics, Langfuse LLM Traces

| Status | Consolidates | Related |
|---|---|---|
| Accepted; alerting and OTel pending | Informal note 5 (Langfuse), DA-50, DA-51, DA-53, DA-70, DA-87 | ADR-004, ADR-021 |

## Context

Langfuse was configured from the start, but no code sent data to it (informal note 5). Dashboard SQL bugs silently broke whole panels (DA-50/51). An AI system needs to answer questions generic APM cannot: which prompt and model produced this answer, how confident was it and why, what did it cost, was it correct?

## Decision

Observe on three complementary planes:

1. **Operational records** in PostgreSQL (`incidents` with provenance, cost, latency, escalation, verification), visualised by **Grafana dashboards over SQL**. Their queries run in CI against a migrated DB.
2. **Service metrics** with Prometheus (`iic_*`: throughput, latency, rule hits, fallback, circuit opens, tokens, cost, budget deviation, PII/redaction counters).
3. **LLM traces** in Langfuse: spans per node, confidence scores, masked by `redact_pii_deep`, with `trace_id` returned in the response for feedback correlation.

Telemetry is **never** on the critical path: missing Langfuse means a no-op decorator.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Records + Prometheus + Langfuse | Chosen |
| B | OpenTelemetry end to end (traces, metrics, logs) | Dossier analysis; planned as an evolution |
| C | Generic APM only (Datadog/New Relic) | Dossier analysis; lacks prompt/score semantics, adds SaaS egress |
| D | Logs only | Dossier analysis |

## Evaluation Criteria

AI-specific insight (prompt, score, cost) · Business KPIs (accuracy, deflection) · Self-hostability/sovereignty · Cost · Correlation with external systems.

## Selected Option

**A.**

## Rationale

- Business KPIs (verified accuracy, deflection, cost per incident) live naturally in SQL rows with provenance; Grafana-on-Postgres needs no extra pipeline.
- Prometheus is the K8s-native standard for service health and SLOs.
- Langfuse provides LLM-specific trace semantics and is self-hostable.

## Trade-offs

| Gained | Given up |
|---|---|
| AI-aware, sovereign observability | Three tools instead of one |
| KPIs from the same rows that form the audit trail | No cross-system trace correlation (no W3C context) |
| Tested dashboards | No alerting rules yet |

## Consequences

- Four Grafana dashboards (COI/IOC, iPaaS, SOC, Systems) read through a read-only DB role.
- `/admin/metrics/domains` complements dashboards for per-domain hit@1, latency and cost.

## Risks

- Detection in production depends on humans watching dashboards until alerts exist.
- Plain-text logs without a correlation id on every line.

## Evidence

- ✅ `packages/core/src/app/metrics.py`, `deploy/grafana/dashboards/`, `deploy/grafana/provisioning/datasources/postgres.yml`
- ✅ `packages/core/src/app/agent/nodes.py` (`observe_span`, `score_current_trace`), `packages/core/src/app/redaction.py::redact_pii_deep`
- 📏 CI `migrations_and_dashboards` (45 queries)
- ✅ `tests/test_metrics_finops.py`, `tests/test_domain_metrics.py`

## Revisit Criteria

- Pilot with on-call duty → versioned alert rules (PrometheusRule) and SLO burn-rate alerts.
- Need to join IIC traces with CPI/ITSM → OTel instrumentation; Langfuse can ingest OTel.
- Kyma go-live → ship logs to the Kyma telemetry module / SAP Cloud Logging.

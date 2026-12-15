# Level 4 — Integration Questions

## Q4.1 — Why synchronous for some channels and asynchronous for others?

**Short answer.** Sync where someone is waiting: a human in the UI, or an agent's tool call. Async where bursts happen and nobody is waiting: monitors and brokers. A cascade of integration failures can fire hundreds of events in seconds. On the sync path that would hit the 10/min limit and the 4-slot bulkhead; on the async path it's levelled by the RQ queue with retries and a DLQ.

**Deep answer.** `/diagnose/async` and the event webhook return 202 with a `job_id`. The worker runs `run_diagnosis`, and RQ retries 3× (10/60/300 s), then parks the job in `FailedJobRegistry`. AMQP consumption uses manual credit, MODIFIED for redelivery and REJECTED to the broker's DMQ after 3 attempts. A2A also has a non-blocking mode with `tasks/get`.

**Evidence.** ADR-005; `packages/core/src/app/queue.py::enqueue_incident_event`; `packages/core/src/app/events/amqp_consumer.py`.

**Follow-ups.** "What if Redis is down?" → the async API returns 503; the webhook falls back to in-process background tasks only in development (not durable, documented).

---

## Q4.2 — How do you handle failures in source systems?

**Short answer.** Connectors never raise. A failure becomes `ConnectorResult(status="error", is_fallback=True)`, which the evidence layer treats as **simulated** data and caps confidence at 0.4. A per-system circuit breaker (5 failures / 30 s, shared via Redis) stops hammering a system that is down. Only availability errors (5xx, 429, network) count; 401/403 never open the circuit, because a wrong credential isn't an outage.

**Evidence.** `packages/core/src/app/connectors/base.py::circuit_breaker_guard`; `tests/test_connector_circuit_breaker.py`; ADR-003.

---

## Q4.3 — How do you guarantee idempotency?

**Short answer.** On the event key `(source, id)`. The first delivery claims it in Redis with `SET NX` and a processing lease; on success it's marked completed for 24 hours; on failure it's released, so the retry can reprocess. RQ's `job_id` adds a second level. The result is one diagnosis per event, even under at-least-once delivery.

**Trade-offs.** If Redis is unavailable it fails *open*: it prefers a duplicate diagnosis to a lost event. The code logs a warning when there are several replicas without Redis.

**Evidence.** `packages/core/src/app/events/idempotency.py::is_duplicate`, `packages/core/src/app/events/idempotency.py::mark_completed`; `tests/test_idempotency.py`; UC-07.

**Follow-ups.** "Is the diagnosis itself idempotent?" → read-only, so a duplicate costs inference but changes nothing in source systems.

---

## Q4.4 — How do you correlate an incident across systems?

**Short answer.** Today, with three keys:
- `incident_id`, generated once per run, returned, persisted and used as the HITL thread id.
- The Langfuse `trace_id`, returned and persisted.
- The CloudEvents `(source, id)`.

Incidents are linked to the systems catalogue by `system_key`, which fails closed when ambiguous (DA-50). **Gap:** no W3C `traceparent` propagation, so traces don't join with CPI or ITSM traces. That's the first observability improvement I'd make.

**Evidence.** `packages/core/src/app/agent/graph.py::run_diagnosis`; DA-50; ch. 14 §14.3.

---

## Q4.5 — Why CloudEvents and AMQP 1.0?

**Short answer.** CloudEvents is the envelope SAP Event Mesh uses for webhook push and it's vendor-neutral. AMQP 1.0 is the native protocol of Solace / Advanced Event Mesh. I learned the protocol point the hard way: the first consumer used `aiormq`, which speaks AMQP 0.9.1. The TLS handshake worked, but nothing was ever consumed. The lesson I keep: verify an integration at a data operation, not at the handshake.

**Evidence.** DA-40; ADR-005.

---

## Q4.6 — Where does IIC sit relative to Integration Suite, Event Mesh, APIM, Cloud ALM?

**Short answer.** IIC complements them; it isn't middleware.
- **Integration Suite / CPI:** a source of facts (OData connector) and of incident events.
- **Event Mesh / AEM:** the event channel.
- **APIM:** a source of throttling and auth analytics.
- **Cloud ALM:** the detection hub; IIC answers *why* and *what to do*.
- **Kyma:** the runtime.
- **Joule:** an agent that can call IIC through A2A/MCP.

**Evidence.** ch. 07 §7.4.

**Follow-ups.** "Why not build it as an iFlow?" → CPI is the wrong place for retrieval, LLM governance and evidence scoring, and it would make the tool depend on the middleware it diagnoses.

---

## Q4.7 — How do you protect against contract changes in SAP APIs?

**Short answer.** OData `$metadata` drift detection. The contract is normalised and hashed canonically, then diffed against an append-only baseline (trigger-protected) and classified as breaking or additive. Only breaking changes open an incident, through a single emission point. If SAP is unreachable the state is `unverified`, which never opens an incident or touches the baseline.

**Evidence.** `packages/core/src/app/contracts/diff.py::diff_contracts`; `tests/test_contracts_e2e.py`; DA-52; UC-09.

---

## Q4.8 — How many connectors are validated against real systems?

**Short answer.** Four:
- ServiceNow, on a Personal Developer Instance.
- Salesforce, on a Developer Edition.
- CAP, on a BTP trial.
- RFC, logon only, against the ABAP Cloud Developer Trial.

The others run in demo mode against recorded vendor responses. APIM's schema is speculative and PO uses a non-public API. I say this up front, and `/health` reports each connector's real mode.

**Evidence.** `docs/en/CONNECTORS.md`; `packages/core/src/app/connectors/__init__.py::connector_status`.

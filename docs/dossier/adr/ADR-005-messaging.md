# ADR-005 — Messaging: CloudEvents 1.0 over Webhook and AMQP 1.0, Redis/RQ Queue, Idempotent Consumers

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-23, DA-32, DA-40, DA-41, P1.1 review (distributed idempotency) | ADR-003, ADR-006, ADR-019, ADR-020 |

## Context

To act as a copilot in operations, IIC must react to incidents **published** by monitors (CPI, Solution Manager, ITSM, SAP Event Mesh/Advanced Event Mesh), not only to explicit API calls. Event sources deliver **at least once**, arrive in bursts (cascading failures), and SAP's brokers speak **AMQP 1.0**. The first AMQP implementation used `aiormq`, which speaks AMQP 0.9.1: the connection appeared to work, but nothing was ever consumed (DA-40).

## Decision

- Event contract: **strict CloudEvents 1.0** with one accepted type, `com.sap.integration.incident.detected.v1`.
- Two transports: an **HTTP webhook** (`POST /events/incident`, 202 Accepted) and an **AMQP 1.0 consumer** on `python-qpid-proton` with a thread-executor wrapper.
- Work is queued in **RQ on Redis** (retries 3× at 10/60/300 s, `FailedJobRegistry` as DLQ). AMQP uses MODIFIED for redelivery and REJECTED → broker DMQ after 3 attempts.
- **Idempotency** on `(source, id)`: a Redis `SET NX` claim with a processing lease → completed (24 h) or released on failure, plus RQ `job_id` as a second level.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | CloudEvents + webhook + AMQP 1.0 (qpid-proton) + RQ + idempotency | Chosen |
| B | Webhook only, synchronous processing | Original DA-23 ("webhook chosen over AMQP because testable end to end without a broker"); superseded for durability |
| C | `aiormq` (AMQP 0.9.1) | Rejected in DA-40: incompatible with Solace/Event Mesh, failure was silent |
| D | Kafka as the internal queue | Dossier analysis |
| E | Celery instead of RQ | Dossier analysis |

## Evaluation Criteria

Compatibility with SAP Event Mesh/AEM · Durability and retry · Exactly-once *effect* under at-least-once delivery · Testability without a broker · Operational weight · Fit with existing Redis.

## Selected Option

**A.**

## Rationale

- CloudEvents is the envelope SAP Event Mesh uses for webhook push and is vendor-neutral. A strict schema gives 422 with the failing field, without echoing the value.
- AMQP 1.0 is the protocol of Solace/AEM. qpid-proton is the reference implementation, and the lesson from DA-40 is to verify at the data-operation level, not the handshake.
- Redis is already needed for the shared circuit breaker, idempotency and A2A tasks, so RQ adds a durable queue with no new infrastructure. Kafka or Celery would add operational weight disproportionate to the volume.
- Idempotency on `(source, id)` turns at-least-once delivery into one diagnosis per event.

## Trade-offs

| Gained | Given up |
|---|---|
| Native fit with SAP brokers and ITSM webhooks | A synchronous library (proton) inside an async app → executor threads |
| Durable retries and DLQ with minimal infrastructure | RQ's simplicity: no partitioning or ordering guarantees |
| Exactly-once effect | Dedup window of 24 h; fail-open to processing when Redis is down (prefers duplicate to loss) |

## Consequences

- Without `REDIS_URL` (development) the webhook runs in `BackgroundTasks`, which is **not durable** and is documented as such.
- Only CloudEvents metadata is logged, never `data`.
- Worker scaling becomes the throughput lever for event traffic.

## Risks

- No end-to-end run against a real Solace/AEM broker; DMQ behaviour depends on broker queue settings.
- Webhook origin is proven only by an API key (no HMAC signature or mTLS).
- One worker replica in Kyma.

## Evidence

- ✅ `packages/core/src/app/models/models.py::IncidentEventEnvelope`, `packages/core/src/app/events/consumer.py::handle_incident_event_async`, `packages/core/src/app/events/amqp_consumer.py::AmqpConsumerTask`
- ✅ `packages/core/src/app/events/idempotency.py::is_duplicate`, `packages/core/src/app/events/idempotency.py::mark_completed`, `packages/core/src/app/events/idempotency.py::release`
- ✅ `packages/core/src/app/queue.py::enqueue_incident_event`
- ✅ `tests/test_casos_de_uso.py::test_uc07_webhook_cloudevents`, `tests/test_idempotency.py`, `tests/test_amqp_consumer.py`, `tests/test_events.py`

## Revisit Criteria

- Event volume needs partitioned, ordered streams (alert storms at 100×+) → AEM queues/partitions per system, or Kafka, with a correlation tier (ADR-019).
- First real AEM tenant → end-to-end validation, including DMQ configuration.
- Security requirement for signed webhooks → HMAC verification or mTLS at the APIRule.

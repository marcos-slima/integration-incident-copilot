# ADR-009 — Vector Store: Qdrant with Native Hybrid (Dense + Sparse) Search

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-1, DA-25, DA-38, DA-45, DA-65, ingestion design (`packages/core/src/app/rag/ingest.py`) | ADR-004, ADR-008 |

## Context

Retrieval needs dense vectors **and** BM25-style sparse vectors in one query with fusion, payload filters, idempotent upserts and an easy self-hosted deployment (workstation, Compose, K8s). The curated corpus is small (15 playbooks, 70 points on k3d); the floor tier is ~29k chunks.

## Decision

Use **Qdrant** (server) with two collections, `sap_incident_docs` (hybrid) and `sap_reference_library` (dense). Point IDs are deterministic (`uuid5(document_id::chunk::i)`), ingestion state is tracked by content hash, and keyword payload indexes exist on `source` and `document_id`.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Qdrant | Chosen |
| B | PostgreSQL + pgvector | Dossier analysis |
| C | Elasticsearch / OpenSearch | Dossier analysis |
| D | Managed vector DB (Pinecone, etc.) | Dossier analysis |
| E | SAP HANA Cloud Vector Engine | Dossier analysis |

## Evaluation Criteria

Native sparse + dense fusion · Self-hostable single binary · Operational weight · Sovereignty (data stays in customer infra) · Idempotent upsert by ID · Scale headroom.

| Criterion | Qdrant | pgvector | OpenSearch | Managed | HANA VE |
|---|---|---|---|---|---|
| Native hybrid + RRF | ++ | − (needs separate FTS/BM25 tuning) | ++ | ± | ± |
| Self-hosted, light | ++ | ++ (if Postgres exists) | − | −− | −− |
| Sovereignty | ++ | ++ | ++ | − | + (if on BTP) |
| Requires SAP licence | no | no | no | no | yes |

## Selected Option

**A.**

## Rationale

- Exact error codes need sparse retrieval, and Qdrant fuses sparse and dense server-side in one call, with no second engine.
- One container locally and in K8s; no JVM cluster.
- Keeps data inside the customer's infrastructure and does not require HANA Cloud, which is the mandatory cost component the product avoids (TCO).
- pgvector would be attractive to consolidate stores, but would need a separate lexical strategy and couple retrieval availability to the records database.

## Trade-offs

| Gained | Given up |
|---|---|
| Hybrid search out of the box | One more stateful service |
| Simple, sovereign deployment | Fewer enterprise features than OpenSearch (security plugins, multi-tenancy) |
| Idempotent ingestion | Re-ingest required when the embedding model changes |

## Consequences

- Kyma bundle does not include Qdrant; it is provisioned separately (k3d overlay provides manifests).
- Graceful degradation when unreachable (DA-65).
- Embedding identity guard prevents mixing 768-d and 384-d vectors.

## Risks

- Single instance today; no backup (curated tier is rebuildable from Git; floor tier from local sources).

## Evidence

- ✅ `packages/core/src/app/rag/retriever.py` (`COLLECTIONS`, `HYBRID_TARGETS`, `SPARSE_MODEL_NAME`), `packages/core/src/app/rag/ingest.py::deterministic_point_id`
- ✅ `docker-compose.yml` (`qdrant`), `deploy/local/qdrant-deployment.yaml`
- 📏 k3d: 15/15 documents indexed in-pod, 70 points; CI `rag-quality` against real Qdrant

## Revisit Criteria

- A customer already runs HANA Cloud with Vector Engine and wants a single platform → adapter behind `retrieve()`.
- Consolidation onto Postgres becomes an operational priority and a sparse/lexical alternative is acceptable → pgvector + `tsvector`.
- Multi-tenant SaaS → collection per tenant or payload-based isolation with filters enforced in code.

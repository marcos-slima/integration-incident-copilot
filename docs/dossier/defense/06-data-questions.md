# Level 6 — Data Questions

## Q6.1 — Why this database?

**Short answer.** PostgreSQL. The registry and budget ledger need ACID transactions, and contract history needs a **database-enforced** append-only guarantee (a trigger). Grafana dashboards are SQL over the same tables; the 45 queries are validated in CI against a freshly migrated DB. It's also optional: without `DATABASE_URL`, IIC runs and simply doesn't record.

**Trade-offs.** Correlation between incidents, systems and contracts is logical rather than foreign-key-enforced, so incidents can be recorded even when the catalogue is incomplete.

**Evidence.** ADR-004; migration 011; CI `migrations_and_dashboards`.

---

## Q6.2 — Why not PostgreSQL for vectors too (pgvector)?

**Short answer.** It was the closest alternative. I chose Qdrant because it fuses dense and sparse (BM25) vectors server-side in one query, and exact error codes need the sparse side. With pgvector I'd need a separate lexical strategy and would tie retrieval availability to the records DB. If store consolidation became the priority, I'd revisit it with `tsvector` for the lexical part.

**Evidence.** ADR-009 (criteria table).

---

## Q6.3 — Why vector storage at all?

**Short answer.** Incidents are described in natural language, in Portuguese and English, with paraphrases ("SM59 won't connect" ≈ "RFC connection refused"). Dense vectors catch the meaning, BM25 catches the codes, and the reranker judges the pair. Keyword search alone misses paraphrases; vectors alone blur codes.

---

## Q6.4 — What is the retention strategy?

**Short answer.** Partial, and I flag it as a gap:
- Idempotency keys and A2A tasks: 24 h.
- Ontology feedback: 7 days.
- Unverified GraphRAG hypotheses: pruned; verified ones are never deleted.
- `incidents` and usage tables: currently **unbounded**.

For a pilot I'd set 13 months online, then archive or delete by job, and add PITR backups.

**Evidence.** ch. 08 §8.6; TD-22.

---

## Q6.5 — How does the data layer scale?

**Short answer.** Qdrant scales by shards and replicas; the curated corpus is small and the floor tier is ~29k chunks. Postgres writes are one insert per diagnosis, so partition `incidents` by month at volume. Redis holds short-lived coordination keys. The real scaling problem at 100× is not storage but **deduplicating alert storms before diagnosis**.

**Evidence.** ch. 15 §15.4.

---

## Q6.6 — How do you protect stored data?

**Short answer.**
- Descriptions are redacted before persistence.
- Evidence (`evidence_json`) and LLM credentials are Fernet-encrypted.
- The app refuses to start with a DB but no master key.
- Grafana reads through a read-only role.
- Checkpoints are redacted before `put`.

**Self-critique:** the master key should come from an external KMS, and a `llm_credentials_master_key` column exists in `llm_runtime_config` that must be removed (TD-14).

**Evidence.** ADR-013; `packages/core/src/app/main.py::_ensure_evidence_key_configured`.

---

## Q6.7 — What happens if you change the embedding model?

**Short answer.** Vector dimensions and score scales change (768-d `nomic-embed-text` vs 384-d `bge-small`). An embedding-identity guard and an index manifest detect the mismatch instead of returning wrong neighbours; you re-ingest, which is idempotent with deterministic IDs. Thresholds measured for one model (e.g. 0.665) must be re-measured, a dependency I call out explicitly.

**Evidence.** `packages/core/src/app/rag/embedding_guard.py`; DA-45; TD-08.

# ADR-004 — Database: Optional PostgreSQL for Records, Registry and Audit; Logical Correlation

| Status | Consolidates | Related |
|---|---|---|
| Accepted | DA-46/47/48, DA-49, DA-50, DA-52, DA-53, DA-60, DA-69, migrations 001–028 | ADR-009, ADR-013, ADR-021 |

## Context

IIC needs durable storage for incident records with provenance (model, prompt digest, cost, verification), a managed model/credential registry, an append-only history of OData contracts, user management, usage metering and, optionally, graph checkpoints. It must also **run with no database at all** ("clone and run", CI, public demo profile).

## Decision

Use **PostgreSQL**, optional through `DATABASE_URL`, managed with **SQLAlchemy + Alembic**. Writes from the pipeline are **best-effort**: a DB failure never fails a diagnosis. Correlation between incidents, systems and contracts is **logical**, not enforced by foreign keys, and **fail-closed on ambiguity**. Sensitive columns are Fernet-encrypted.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | PostgreSQL, optional, best-effort writes, logical correlation | Chosen |
| B | Mandatory database for every deployment | Dossier analysis; conflicts with "clone and run" (DA-46 "default OFF") |
| C | Document store (MongoDB) | Dossier analysis |
| D | SQLite embedded | Dossier analysis |
| E | Strict foreign keys between incidents, systems and contracts | Rejected: `system_contracts` append-only without FK (invariant 16); correlation computed (DA-50) |

## Evaluation Criteria

Transactional integrity for the registry and ledger · Database-enforced guarantees (append-only) · Analytics/Grafana friendliness · Multi-replica writes · Optionality · Operational familiarity in SAP customer landscapes.

## Selected Option

**A.**

## Rationale

- The registry, budget ledger and user activation need ACID transactions; the contract history needs a **database-enforced** append-only guarantee (trigger, migration 011).
- Grafana dashboards are SQL over the same tables (45 queries validated in CI). PostgreSQL is also TimescaleDB-compatible if time-series volume grows.
- SQLite cannot take concurrent writes from several pods; a document store weakens triggers and SQL analytics.
- Optionality keeps CI and demos dependency-free; best-effort writes keep availability independent of the audit store.
- Logical correlation lets incidents be recorded even when the systems catalogue is incomplete, without guessing when it is ambiguous.

## Trade-offs

| Gained | Given up |
|---|---|
| Strong guarantees where they matter (registry, append-only) | Referential integrity across incidents ↔ systems |
| No DB needed to run | Profiles without a DB have no audit trail (Kyma today) |
| One store for records, registry, FinOps | Another stateful service to operate when enabled |

## Consequences

- `alembic check` in CI ensures ORM == migrations; dashboards' SQL runs against a fresh migrated DB.
- With `DATABASE_URL` set, startup **requires** the master key (no silent plaintext evidence).
- Retention and backups become necessary as soon as a real pilot starts.

## Risks

- Unbounded growth of `incidents` and usage tables (no retention).
- `llm_runtime_config.llm_credentials_master_key` column puts a key next to the ciphertext if ever used (TD-14).
- DA-82 tables with no mechanism behind them (TD-12).

## Evidence

- ✅ `packages/core/src/app/services/incident_repository.py`, `packages/core/src/app/admin/models.py`, `packages/core/src/app/contracts/baseline.py`
- ✅ `alembic/versions/011_system_contracts_append_only.py`, `alembic/versions/009_encrypt_evidence_json.py`, `alembic/versions/013_grafana_read_only_role.py`
- ✅ `packages/core/src/app/main.py::_ensure_evidence_key_configured`
- 📏 CI job `migrations_and_dashboards` (Postgres 16, `alembic upgrade head` + `alembic check` + 45 queries)
- ✅ `tests/test_contracts_e2e.py` (real Postgres)

## Revisit Criteria

- Multi-tenant SaaS operation → row-level security or schema per tenant (and implement `tenant_id`, IIC-AUD-208).
- Incident volume beyond ~10M rows/year → monthly partitioning, TimescaleDB, or archival to object storage.
- A customer mandates SAP HANA Cloud → SQLAlchemy dialect evaluation; the triggers would need porting.

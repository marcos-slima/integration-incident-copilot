# IIC — Architecture Decision Records (Catalogue)

These 21 ADRs **consolidate** the ~90 decision records (DA-n) kept in `docs/DECISOES_DE_ARQUITETURA.md` and indexed in `CLAUDE.md`. Each DA is the dated, detailed record of one decision as it was made. Each ADR is the defensible, thematic view: the problem, the options, the criteria, why the choice won, what it cost, how it is proven, and when to reconsider. DA numbers are cited as history and evidence; ADRs never contradict the code.

## Format

Every ADR follows the same structure: **Context · Decision · Alternatives · Evaluation Criteria · Selected Option · Rationale · Trade-offs · Consequences · Risks · Evidence · Revisit Criteria.**

Alternatives are labelled by origin:
- **Recorded:** the option is discussed or rejected in a DA.
- **Dossier analysis:** the option was not recorded at the time; it is evaluated here so the decision can be defended against it.

## Catalogue

| ADR | Theme | Decision in one line |
|---|---|---|
| [ADR-001](ADR-001-overall-architecture.md) | Overall Architecture | Modular monolith with a deterministic LangGraph pipeline; LLM confined to one node type |
| [ADR-002](ADR-002-cloud-architecture.md) | Cloud Architecture | One portable image; SAP BTP Kyma as target; inference outside the pods |
| [ADR-003](ADR-003-integration-architecture.md) | Integration Architecture | Canonical contract, thin channel adapters, read-only connector registry that never raises |
| [ADR-004](ADR-004-database.md) | Database | Optional PostgreSQL, best-effort writes, logical fail-closed correlation, encrypted columns |
| [ADR-005](ADR-005-messaging.md) | Messaging | CloudEvents 1.0 over webhook and AMQP 1.0, RQ/Redis queue, idempotent consumers |
| [ADR-006](ADR-006-api-strategy.md) | API Strategy | REST, events, MCP, A2A over one pipeline; one credential per surface |
| [ADR-007](ADR-007-ai-model.md) | AI Model | Local-first open-weight LLM behind a provider-agnostic gateway; selection on the real pipeline |
| [ADR-008](ADR-008-rag.md) | RAG | Hybrid retrieval + cross-encoder + calibrated post-rerank admission + top-1 context |
| [ADR-009](ADR-009-vector-store.md) | Vector Store | Qdrant with native dense + sparse fusion |
| [ADR-010](ADR-010-agent-architecture.md) | Agent Architecture | Deterministic supervisor, persona specialists, bounded ReAct, HITL before the LLM |
| [ADR-011](ADR-011-tool-architecture.md) | Tool Architecture | Minimal read-only tools, YAML capability contracts, fail-closed enforcement |
| [ADR-012](ADR-012-prompt-strategy.md) | Prompt Strategy | Versioned, digest-gated prompt; persona template; structured output; guardrails in code |
| [ADR-013](ADR-013-security.md) | Security | Confidential by default; sovereignty by real origin; fail-closed; encryption at rest |
| [ADR-014](ADR-014-identity.md) | Identity | Credential per surface; session cookies for humans; no silent open mode |
| [ADR-015](ADR-015-observability.md) | Observability | SQL records + Prometheus + Langfuse; telemetry never on the critical path |
| [ADR-016](ADR-016-cicd.md) | CI/CD | GitHub Actions with machine-verified invariants; CD manual until production exists |
| [ADR-017](ADR-017-deployment.md) | Deployment | One immutable image; Compose profiles; Kustomize base + overlays; k3d validation |
| [ADR-018](ADR-018-testing.md) | Testing | Real graph with substituted edges; real services in CI; AI quality evaluated separately |
| [ADR-019](ADR-019-scalability.md) | Scalability | Stateless replicas, Redis-shared state, bulkheads, queue-based load levelling |
| [ADR-020](ADR-020-resilience.md) | Resilience | Fail-soft availability, fail-closed security, typed failures, transport-only fallback |
| [ADR-021](ADR-021-cost-optimization.md) | Cost Optimization | Avoid the call, budget before it, meter after it, route by cost within policy |

## How the ADRs depend on each other

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    A1["001 Overall"] --> A10["010 Agents"]
    A1 --> A2["002 Cloud"]
    A1 --> A3["003 Integration"]
    A10 --> A11["011 Tools"]
    A10 --> A12["012 Prompt"]
    A12 --> A7["007 Model"]
    A12 --> A8["008 RAG"] --> A9["009 Vector"]
    A3 --> A5["005 Messaging"]
    A3 --> A6["006 API"] --> A14["014 Identity"]
    A7 --> A13["013 Security"]
    A11 --> A13
    A2 --> A17["017 Deploy"] --> A19["019 Scale"] --> A20["020 Resilience"]
    A7 --> A21["021 Cost"]
    A16["016 CI/CD"] --> A18["018 Testing"]
    A4["004 Database"] --> A15["015 Observability"]
    classDef c fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    class A1,A2,A3,A4,A5,A6,A7,A8,A9,A10,A11,A12,A13,A14,A15,A16,A17,A18,A19,A20,A21 c
```

## DA → ADR map

| DA | Topic | ADR |
|---|---|---|
| DA-1 | RAG top-1 context | 008, 012, 021 |
| DA-2 | `seed=42` determinism | 007 |
| DA-3 | Guardrails in code | 001, 012 |
| DA-4, DA-8, DA-12, DA-92 | Model comparisons and canonical model | 007 |
| DA-14 | A2A layer | 006 |
| DA-15/16/17 | Evidence/Trust layer, `is_grounded`, reference fallback | 001, 008, 012 |
| DA-18 | Mandatory auth, generated keys | 006, 014 |
| DA-19 | MCP server, read-first | 006, 011 |
| DA-20 | Hybrid inference (transport-only fallback) | 007, 020 |
| DA-21 | GraphRAG hardening | 020 |
| DA-22 | Supervisor + specialists | 001, 003, 010 |
| DA-23 | Event ingestion | 005, 006 |
| DA-24 | Kyma deployment | 002, 017, 019 |
| DA-25 | Post-rerank threshold, Evidence v2 | 008 |
| DA-26 | AI Gateway v1 | 001, 013, 021 |
| DA-27 | Capability registry fail-closed | 011, 013 |
| DA-28 | GraphRAG `VERIFIED_AS` | 008, 010 |
| DA-29 | Reranker benchmark | 008, 018 |
| DA-30 | PII redaction, smart truncation | 012, 013 |
| DA-32, DA-40 | AMQP 1.0 consumer, aiormq → qpid-proton | 005 |
| DA-33, DA-35 | Rule engine; real readiness | 001, 020, 021 |
| DA-34, DA-56, DA-59 | Connectors (SFSF, PO/PI, multi-vendor pattern) | 003 |
| DA-38 | Swappable embedding backend for CI | 008, 016 |
| DA-39, DA-43 | Sovereignty mode; origin-based policy | 013 |
| DA-41 | Redis-shared circuit breaker | 019, 020 |
| DA-42 | Sigmoid calibration | 008 |
| DA-44 | Deterministic escalation signal | 010, 021 |
| DA-45 | Provider universality, embedding identity | 002, 007, 008 |
| DA-46/47/48 | Registry, encrypted credentials, real metering | 004, 013, 021 |
| DA-49, DA-50 | Systems catalogue, correlation | 004 |
| DA-51 | Quality gates | 016, 018 |
| DA-52 | Contract drift | 003, 004 |
| DA-53 | Versioned prompt | 012 |
| DA-54, DA-55 | Session login, user lifecycle | 014 |
| DA-57, DA-71 | Web search sources; sanitised results | 011 |
| DA-58 | Coverage map | 003 |
| DA-60 | Encrypted evidence | 004, 013 |
| DA-61, DA-62 | SKOS taxonomy, Neo4j loader | 008 (knowledge) |
| DA-63 | Declarative skills | 010, 011 |
| DA-65 | RAG graceful degradation | 008, 020 |
| DA-66, DA-72 | Policy engine; registry routing | 021 |
| DA-67 | Task budget | 021 |
| DA-68 | Failure taxonomy | 020 |
| DA-69 | Checkpointing (redacted) | 010, 013 |
| DA-70, DA-87 | Metrics/FinOps; domain dashboard | 015 |
| DA-73, DA-74 | UI and content language | 006, 012 |
| DA-75 | HITL before the LLM | 010, 021 |
| DA-76, DA-83 | AI warning; XAI explanation | 012 |
| DA-80 | NER/DLP (not yet wired) | 013 |
| DA-82 | Rollback schema (mechanism removed) | 017 |
| DA-86 | Knowledge document versions | 008 |
| DA-88 | Load-test harness | 018, 019 |
| DA-89, DA-90 | Compliance export; GRC mapping | 013 |
| DA-91 | RBAC tests | 014 |

# 11 — Cloud & Infrastructure Architecture

> **Review note.** The dated k3d evidence covers a Kubernetes overlay that excludes APIRule. Production ingress, identity, routing and inference still need validation on a managed Kyma instance. [Lab evidence](../EVIDENCIA_K3D_2026-10-18.md).

IIC is **cloud-portable by construction**: one OCI image, configured only through environment variables, with optional backing services. The same image runs natively on a workstation, in Docker Compose, on generic Kubernetes (k3d) and on SAP BTP Kyma.

## 11.1 Environments

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    DEV["<b>Development</b><br/>native uv + Ollama<br/>or Compose profiles<br/>GMKtec EVO-X2"]
    CI["<b>Integration / Test</b><br/>GitHub Actions<br/>ephemeral Qdrant · Neo4j<br/>Postgres · compose smoke"]
    QA["<b>Pre-production</b><br/>k3d (k3s 1.35)<br/>Kyma base<br/>+ k3d-specific overlay"]
    PRD["<b>Production target</b><br/>SAP BTP Kyma<br/>HPA 2–6 · APIRule"]
    DEV --> CI --> QA --> PRD
    classDef ok fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    classDef gap fill:#fffbe6,stroke:#c9a92b,color:#1a1a1a,stroke-dasharray: 4 3
    class DEV,CI,QA ok
    class PRD gap
```

| Environment | Purpose | Infrastructure | Status |
|---|---|---|---|
| Development | Build, debug, evaluate models | Workstation (AMD Ryzen AI Max+ 395, 128 GB unified RAM, ROCm), `uv` + Python 3.12, Ollama native, Docker Compose profiles | ✅ |
| Integration/Test | Automated quality on every push/PR + nightly | GitHub Actions `ubuntu-latest`, service containers (Qdrant, Neo4j, Postgres) | ✅ |
| Pre-production | Prove the K8s bundle on real Kubernetes | k3d single node, `deploy/local/` overlay adds Qdrant + Redis, `scripts/k3d-validate.sh` | 📏 2026-10-18 |
| Production | Customer-facing runtime | SAP BTP Kyma (`deploy/kyma/`) | ⚠️ Not provisioned: Kyma trial access requested, not granted |

There is no separate QA environment. k3d plays the pre-production role, and its result is evidence of manifest correctness, not of production capacity.

## 11.2 Compute and containers

| Aspect | Design | Evidence |
|---|---|---|
| Image | Multi-stage: `node:22-slim` builds the SPA → `python:3.12.15-slim` builder with pinned `uv` → runtime as non-root `appuser`; `/app/data` owned by `appuser` (k3d bug fix) | `Dockerfile` |
| CPU-only ML | `torch` pinned to the CPU index (removes ~4.5 GB of CUDA from the image); reranker and fastembed run on CPU | `pyproject.toml` (`[tool.uv.sources]`) |
| Roles | Same image: API (`uvicorn`) and worker (`rq worker diagnosis`) | `deploy/kyma/deployment.yaml`, `deploy/kyma/worker.yaml` |
| Resources (API and worker) | requests `250m` / `1536Mi`, limits `1000m` / `2Gi`, measured on 2026-10-07 (DEP-01) | manifests |
| Scaling | HPA min 2, max 6, CPU 70 % (API only; worker fixed at 1) | `deploy/kyma/hpa.yaml`; 📏 k3d 1→2 |
| Probes | Readiness `/ready` (probes configured dependencies; 503 if degraded), liveness `/health` | `packages/core/src/app/main.py` |
| Security context | `runAsNonRoot`, uid 1000, seccomp, drop ALL, no privilege escalation | `deploy/kyma/deployment.yaml` |

**Why 1.5 GiB per pod.** The pod holds the cross-encoder reranker, the fastembed model and the BM25 model in memory, and PyTorch's CPU runtime dominates the footprint. This is the main driver of per-replica cost, and it is why GPU inference was deliberately kept **outside** the pod (Ollama or a managed endpoint).

## 11.3 Networking, ingress, DNS, certificates

| Layer | Kyma | Compose |
|---|---|---|
| Ingress | `APIRule` (`gateway.kyma-project.io/v1beta1`) on `kyma-system/kyma-gateway`, host `integration-incident-copilot.<CLUSTER_DOMAIN>` | `127.0.0.1` port bindings |
| TLS / certificates | Terminated at the Kyma Istio gateway (cluster wildcard certificate) | Not applicable (loopback) |
| Service | ClusterIP `:80` → container `:8000` | — |
| East-west | Plain in-cluster DNS (`qdrant:6333`, `redis:6379`) | Compose network |
| Egress | LLM endpoints, SAP/SaaS systems, approved web sources | Same |

⚠️ The `v1beta1` APIRule schema is deprecated in recent Kyma versions; migrate to APIRule v2 together with the JWT access strategy. No `NetworkPolicy` restricts egress yet.

## 11.4 Managed services and data planes

| Service | Kyma deployment model | Alternative on BTP / hyperscaler |
|---|---|---|
| Qdrant | Provisioned separately (Helm chart or the `deploy/local/` manifests) | Qdrant Cloud; or pgvector + sparse alternative (see ch. 08 trade-off) |
| Redis | Provisioned separately | A managed Redis from the hyperscaler under the BTP subaccount (Azure Cache, ElastiCache, Memorystore); check current BTP service availability per region |
| PostgreSQL | **Not in the Kyma profile** (no `DATABASE_URL`) | BTP PostgreSQL, hyperscaler option |
| Neo4j | Off | AuraDB |
| LLM | OpenAI + Azure OpenAI (allowlisted) | SAP Generative AI Hub (would be another origin under the same policy) |
| Secrets | K8s Secret | BTP Credential Store / external-secrets operator |
| Observability | Langfuse host empty in Kyma ConfigMap; `/metrics` for Prometheus | Kyma telemetry module, SAP Cloud Logging |

## 11.5 Configuration management

- **Twelve-factor configuration:** `packages/core/src/app/config.py` (pydantic-settings) is the only reader of the environment. `.env.example` documents every variable, and the `docs_env_vars` gate fails if a document cites a variable the code does not read.
- **Runtime overrides:** with the DB enabled, `llm_runtime_config` overrides selected settings without a redeploy, edited from `/admin` (DA-46).
- **Kustomize:** `deploy/kyma/kustomization.yaml` is the base; `deploy/local/kustomization.yaml` overlays it for k3d. The Kyma files are reused without being copied.
- **Immutable image tags:** the Kyma manifest uses `<REGISTRY>/integration-incident-copilot:<TAG>` and immutable tags are required (commit `ba63b0f`).

## 11.6 Infrastructure as Code status

| Item | State |
|---|---|
| K8s manifests (Deployment, HPA, Service, APIRule, ConfigMap, Secret template, worker, namespace) | ✅ Versioned, Kustomize |
| Local stack | ✅ `docker-compose.yml` with profiles |
| Grafana provisioning + dashboards | ✅ `deploy/grafana/` (4 dashboards) |
| BTP subaccount, Kyma cluster, entitlements, service instances | ⚠️ Manual (no Terraform `sap/btp` provider, no `btp` CLI scripts) |
| Qdrant / Redis on Kyma | ⚠️ Manual (only k3d manifests exist) |
| Image registry and push | ⚠️ No pipeline step pushes images (CI only runs `docker build`) |

## 11.7 Infrastructure risks

| Risk | Impact | Mitigation |
|---|---|---|
| Kyma never exercised | Unknown platform-specific issues (APIRule version, Istio sidecars, egress) | k3d evidence narrows it; first real deploy must run `scripts/k3d-validate.sh`-equivalent checks |
| Local LLM host is a single workstation | SPOF for local inference | Policy-respecting cloud fallback; for customers, a second inference node or managed endpoint |
| No DB in Kyma profile | No audit trail, no admin, no FinOps in that profile | Add managed Postgres before any customer pilot |
| Embedding backend differs between environments (768-d vs 384-d) | Wrong-neighbour retrieval if indexes are mixed | Embedding identity guard + re-ingest per environment (DA-45) |

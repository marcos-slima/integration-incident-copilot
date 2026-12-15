# ADR-017 — Deployment: One Immutable Image, Compose Profiles Locally, Kustomize Base + Overlays for Kubernetes

| Status | Consolidates | Related |
|---|---|---|
| Accepted; Kyma apply pending access | DA-24, informal note 23 (multi-stage build), DEP-01 (resources), k3d validation 2026-10-18 | ADR-002, ADR-016, ADR-019 |

## Context

The same product must start with **zero infrastructure** (developer, CI), with **optional services** (observability, async, GraphRAG, local mail), on **generic Kubernetes** and on **SAP BTP Kyma**. Earlier images could not be built from a clean clone (the frontend was not built inside), ran as root, re-synced dependencies on start, and failed to write `/app/data` in-pod.

## Decision

- **Multi-stage Dockerfile:** `node:22-slim` builds the SPA → `python:3.12.15-slim` builder with a pinned `uv` and a locked sync → runtime as non-root `appuser`, `CMD` calls `.venv/bin/uvicorn` directly, data directory owned by `appuser`, torch from the CPU index.
- **Compose profiles:** default (`api`, `qdrant`), `observability`, `async`, `graphrag`, `container-ollama`, `mailpit`, `messagepit`, with ports bound to `127.0.0.1`.
- **Kustomize:** `deploy/kyma/` is the base (namespace, Deployment, HPA, worker, Service, APIRule, ConfigMap, Secret template). `deploy/local/` overlays it for k3d with Qdrant and Redis, so the base is never copied.
- **Immutable image tags**; `secret.yaml` never committed (template only).
- **Validation script** `scripts/k3d-validate.sh` performs build → import → apply → rollout → probes → auth → diagnoses.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | One image + Compose profiles + Kustomize base/overlays | Chosen |
| B | Helm chart | Dossier analysis |
| C | Separate images per role (API, worker) | Dossier analysis |
| D | Copy manifests per environment | Rejected: k3d overlay reuses and patches the Kyma base |
| E | Buildpacks (CF) | ADR-002 |

## Evaluation Criteria

Reproducibility from a clean clone · Environment parity · Simplicity for one maintainer · Proof on real Kubernetes before Kyma · Image size and security.

## Selected Option

**A.**

## Rationale

- One image guarantees that what was validated on k3d is what runs on Kyma; roles differ only by command.
- Kustomize overlays fit a small set of environments without templating complexity; Helm would add value only for third-party distribution.
- Profiles keep "clone and run" true while making every optional service one flag away.

## Trade-offs

| Gained | Given up |
|---|---|
| Parity and reproducibility | ~1.5 GiB per pod (ML dependencies shared by both roles) |
| Simple manifests | No Helm values interface for customers |
| Proven on real K8s | Kyma specifics still unproven |

## Consequences

- Resource requests/limits (250m/1536Mi → 1000m/2Gi) come from a measurement (DEP-01), not a guess (the original values were guesses, DA-24 limitation).
- Readiness gates traffic on dependency health; rollbacks are `kubectl rollout undo` on immutable tags.

## Risks

- No registry push, SBOM or signing in CI; manual apply.
- APIRule `v1beta1` deprecation; worker without probes (IIC-AUD-314).

## Evidence

- ✅ `Dockerfile`, `docker-compose.yml`, `deploy/kyma/kustomization.yaml`, `deploy/local/kustomization.yaml`, `scripts/k3d-validate.sh`
- ✅ `tests/test_kyma_manifests.py`, `tests/test_local_overlay.py`; CI `compose-smoke`, `docker-build`
- 📏 `docs/EVIDENCIA_K3D_2026-10-18.md`

## Revisit Criteria

- Distribution to customers' clusters → Helm chart (or Kustomize remote base) with documented values.
- Separate scaling of worker vs API with different resources → split images or slim the worker.
- GitOps adoption → Argo CD/Flux applications pointing at the overlays.

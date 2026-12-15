# ADR-002 — Cloud Architecture: Portable Container, SAP BTP Kyma as Target Runtime

| Status | Consolidates | Related |
|---|---|---|
| Accepted; production target not yet provisioned | DA-24, DA-38, DA-39, DA-45 | ADR-001, ADR-017, ADR-019 |

## Context

The target customers include SAP landscapes **with** BTP and landscapes **without** it (ECC on-premise, no BTP AI budget). The product must run on a workstation for development and demos, in a customer's Kubernetes, and on SAP BTP. Inference may be local (Ollama) or a provider the customer already has.

## Decision

Package IIC as **one OCI image** configured only through environment variables, with every backing service optional. Use **SAP BTP Kyma** (Kubernetes) as the production target and **generic Kubernetes (k3d)** as the proof that the same bundle runs anywhere. Keep GPU inference **outside** the application pods.

## Alternatives

| # | Option | Source |
|---|---|---|
| A | Portable container; Kyma target; inference external | Chosen (DA-24) |
| B | SAP BTP Cloud Foundry (buildpack) | Dossier analysis |
| C | SAP AI Core as the runtime for the whole application | retired historical material (not validated evidence) |
| D | Hyperscaler-native PaaS (Azure Container Apps, AWS ECS) only | Dossier analysis |
| E | Deeper BTP integration first (XSUAA, Destination service, Connectivity) | Explicitly scoped out in DA-24 ("real manifests, not deeper BTP integration") |

## Evaluation Criteria

Portability (BTP and non-BTP) · SAP ecosystem fit · Operational control (HPA, sidecars, workers) · Cost · Ability to run heavy Python ML dependencies · Time to first deploy.

## Selected Option

**A**, with E deferred.

## Rationale

- Kyma is SAP's Kubernetes runtime on BTP. It supports multi-container workloads, HPA, a worker deployment and APIRule ingress, and the same manifests work on any Kubernetes. That serves both customer types with one artefact.
- Cloud Foundry buildpacks fit poorly with a ~1.5 GiB footprint that includes PyTorch (CPU), fastembed and a separate RQ worker, and they offer less control over probes and scaling.
- AI Core is an inference and training platform, not an application runtime. Requiring it would exclude the customers the product exists for.
- Deeper BTP bindings (XSUAA, Destinations) would tie the core to BTP. They belong at the edge (APIRule JWT, connector configuration) when a BTP customer needs them.

## Trade-offs

| Gained | Given up |
|---|---|
| One artefact for BTP, any K8s, Compose | BTP-native conveniences (Destination service, XSUAA scopes) not used yet |
| Inference choice independent of the app tier | A separate inference tier to operate when local |
| Small, CPU-only image (torch CPU wheel) | GPU reranking not available in-pod |

## Consequences

- Configuration differs per environment only through the ConfigMap/Secret (e.g. Kyma: `gpt-4o-mini` + Azure fallback, `cloud_with_dlp`, `fastembed`).
- Embedding backends can differ per environment, so an **embedding identity guard** is required (DA-45).
- Qdrant and Redis are provisioned separately on Kyma; no Postgres in the Kyma profile today.

## Risks

- Kyma-specific behaviour (APIRule schema version, Istio, egress) is unverified because cluster access was never granted.
- Without Postgres, the Kyma profile has no audit trail.

## Evidence

- ✅ `deploy/kyma/` (Deployment, HPA 2–6, worker, APIRule, ConfigMap, Secret template, Kustomize)
- ✅ `Dockerfile` (multi-stage, non-root, CPU torch)
- 📏 `docs/EVIDENCIA_K3D_2026-10-18.md`: base applied with the local overlay on k3s, rollout, probes, auth, diagnoses, HPA 1→2
- ✅ `tests/test_kyma_manifests.py`

## Revisit Criteria

- First BTP customer requires XSUAA/IAS and the Destination service → implement edge bindings (APIRule v2 JWT, destination lookup in connectors).
- GPU reranking or local inference must be co-located → separate GPU node pool.
- A customer standardises on Cloud Foundry only.

# Nível 8 — Perguntas de DevOps

## P8.1 — Explique seu CI/CD.

**Resposta curta.** Dois workflows no GitHub Actions.
- `tests.yml`: lint e formatação, cerca de 1,94 mil testes com piso de cobertura de 80 %, pip-audit + bandit + gitleaks, smoke test do Compose, qualidade do RAG contra um Qdrant real, smoke test do Neo4j, build do frontend e build Docker.
- `quality.yml`: 24 gates determinísticos a cada push e toda noite, migrations do Alembic mais as 45 consultas dos dashboards num Postgres real, e uma avaliação manual do LLM.

O CI é automatizado; a entrega é manual por enquanto, porque ainda não existe ambiente de produção.

**Resposta aprofundada: o que tem de diferente.** Os gates transformam **afirmações** da documentação e das medições em falhas de build:
- uma DA citada no código mas ausente do índice;
- um `file.py::symbol` na documentação que não existe mais;
- uma variável de ambiente citada nos docs que o código não lê;
- um prompt alterado sem reavaliação;
- um conector sem uma das 9 superfícies;
- uma troca de reranker sem evidência estatística.

Eu acrescentei um gate cada vez que um tipo de desvio me pegou uma vez.

**Evidência.** ADR-016; cap. 12.

---

## P8.2 — O que acontece depois de um commit?

**Resposta curta.** O pre-commit roda ruff, formatação, gitleaks e checagens de YAML localmente. O push ou PR dispara os workflows do IIC. O seletor de mudanças determina o escopo e os jobs de status agregam os resultados. Um PR de release atualiza o changelog e cria a tag. O deploy é o `scripts/k3d-validate.sh` em pré-produção e `kubectl apply -k deploy/kyma` com tag imutável no Kyma.

**Autocrítica.** Ainda não há push para registry, SBOM nem assinatura; a validação no k3d não está no CI; as tags `v2.0.x` são anteriores à `v1.4.0` e precisam ser arrumadas.

---

## P8.3 — Quais são seus quality gates?

**Resposta curta.** Vinte e quatro verificações registradas, com estas famílias principais:
- **Dados de avaliação:** esquema do dataset, mistura de dificuldade, cobertura do corpus.
- **Invariantes de IA:** significância do reranker, configs do promptfoo, linha de base do LLM, avaliação do modelo implantado, digest do prompt.
- **Log de decisões:** DAs documentadas, registradas, únicas, índice atualizado, frescor das candidatas.
- **Integridade dos docs:** marcação, referências de código, variáveis de ambiente.
- **Superfícies do produto:** alcance dos conectores, mapa de cobertura, i18n.

Mais cobertura ≥ 80 %, `alembic check` e o SQL dos dashboards.

**Evidência.** `scripts/quality_gate.py`; `packages/core/src/app/evaluation/gates.py`.

---

## P8.4 — Como você faz rollback?

**Resposta curta.** Aplicação: `kubectl rollout undo`. Tags de imagem imutáveis tornam o rollback exato, e o gating por readiness faz uma versão ruim nunca receber tráfego, porque o `/ready` devolve 503 se as dependências não estão saudáveis. Esquema: correção para frente por padrão, com downgrades do Alembic disponíveis. Eu removi um "endpoint de rollback" (DA-82) porque ele não desfazia nada de verdade. Um placebo é pior que uma lacuna assumida.

---

## P8.5 — Como você trata deploys que falham?

**Resposta curta.** O rolling update mantém os pods antigos atendendo enquanto os novos falham no readiness. O liveness reinicia pods travados. O script do k3d verifica rollout, probes, autenticação e diagnósticos reais antes de eu promover. O que falta para produção: alertas de progress deadline e rollback automático em caso de falha de readiness.

---

## P8.6 — Como você entrega com segurança sendo um mantenedor único que trabalha com agentes de código de IA?

**Resposta curta.** Com invariantes verificados por máquina. `CLAUDE.md` e `AGENTS.md` listam as decisões que os agentes não podem mudar sem uma DA, os gates pegam desvios e os diagramas são gerados a partir do código. Auditorias independentes (R1–R5) revisam o desenho, com achados numerados rastreados até o commit que os corrige. Aprendi isso depois que uma mudança gerada por IA sobrescreveu o trabalho de uma sessão paralela.

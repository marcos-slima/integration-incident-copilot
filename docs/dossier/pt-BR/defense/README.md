# IIC — Guia de Entrevista e Defesa Arquitetural do Arquiteto

> **Nota de revisão.** As medições abaixo são resultados históricos datados. Consulte o [registro da revisão](../../REVISAO.md).

> Versão em português (pt-BR) de [`docs/dossier/defense/`](../../defense/README.md). Os capítulos do dossiê, as ADRs e as evidências citadas estão em inglês; os caminhos de código são os mesmos. Se esta versão e a inglesa divergirem, valem o código e a versão inglesa.

Simulação de um **Architecture Review Board / Technical Deep Dive**. As perguntas ficam mais difíceis a cada nível, do executivo (Nível 1) às perguntas de pressão (Nível 10). O objetivo não é decorar respostas: é entender o raciocínio bem o bastante para responder perguntas que *não* estão neste guia.

**Sobre os termos.** Termos que o mercado SAP brasileiro usa em inglês ficam em inglês: *trade-off*, *pipeline*, *fallback*, *guardrails*, *rollback*, *deploy*, *circuit breaker*, *quality gate*. Em entrevista no Brasil, falar "trade-off" soa natural; traduzir para "compromisso" soa estranho.

## Conteúdo

| Arquivo | Nível | Público simulado |
|---|---|---|
| [01 Perguntas executivas](01-perguntas-executivas.md) | N1 | CIO, CTO, patrocinador do cliente, recrutador |
| [02 Perguntas de arquitetura de solução](02-perguntas-arquitetura.md) | N2 | Arquiteto corporativo / de soluções |
| [03 Perguntas de arquitetura de software](03-perguntas-software.md) | N3 | Arquiteto de software, desenvolvedor sênior |
| [04 Perguntas de integração](04-perguntas-integracao.md) | N4 | Arquiteto de integração (SAP BTP / Integration Suite) |
| [05 Perguntas de IA](05-perguntas-ia.md) | N5 | Arquiteto de IA, engenheiro de ML |
| [06 Perguntas de dados](06-perguntas-dados.md) | N6 | Arquiteto de dados / cloud |
| [07 Perguntas de segurança](07-perguntas-seguranca.md) | N7 | Arquiteto de segurança, CISO |
| [08 Perguntas de DevOps](08-perguntas-devops.md) | N8 | Engenheiro de DevOps / plataforma |
| [09 Confiabilidade e escalabilidade](09-perguntas-confiabilidade-escalabilidade.md) | N9 | SRE, arquiteto cloud |
| [10 Perguntas de custo](10-perguntas-custo.md) | — | FinOps, CIO |
| [11 Perguntas de desafio (red team)](11-perguntas-desafio.md) | N10 | Arquiteto principal / CTO sob pressão |
| [12 Matriz de Defesa Arquitetural](12-matriz-defesa-arquitetural.md) | — | Folha de revisão em uma página |
| [13 Revisão Red Team da arquitetura](13-revisao-red-team.md) | — | Autocrítica com severidade |
| [14 Avaliação de maturidade](14-avaliacao-maturidade.md) | — | Maturidade por dimensão |
| [15 Apresentação executiva](15-apresentacao-executiva.md) | — | Roteiro de 10–15 minutos |

## Estrutura das respostas

Toda resposta começa com uma **resposta curta** e aponta a **evidência**. As outras partes aparecem quando a pergunta pede; nas perguntas centrais, todas estão presentes:

| Parte | Para quê | Duração |
|---|---|---|
| **Resposta curta** | O que você fala primeiro | 30–60 s |
| **Resposta aprofundada** | Se pedirem "aprofunde" | 2–5 min |
| **Racional** | Por que a decisão foi tomada | — |
| **Trade-offs** | O que se abriu mão; diga antes que encontrem | — |
| **Alternativas / por que não** | Mostra que a decisão foi uma escolha | — |
| **Evidência** | Código, teste, medição ou DA/ADR que você pode mostrar | — |
| **Próximas perguntas** | O que o entrevistador provavelmente pergunta em seguida | — |

## Cinco regras para defender o IIC

1. **Comece pelo princípio, depois o mecanismo, depois a evidência.** "Determinístico primeiro. O rule engine responde erros conhecidos antes de qualquer chamada ao LLM. O UC-01 mostra o IDoc 51 respondido com zero chamadas ao LLM."
2. **Separe o que foi validado do que foi projetado.** Diga "validado no k3d" e "projetado para o Kyma, ainda não aplicado". Misturar os dois é como se perde credibilidade.
3. **Nomeie o trade-off antes deles.** Toda escolha abriu mão de algo; assumir isso mostra que foi decisão, não acidente.
4. **Use números só quando souber a fonte.** 17/17 no promptfoo (2026-10-13); Hit@1 0,978 com n=90, sem diferença significativa; 1.943 testes, 84 % de cobertura (R5); HPA de 1 para 2 pods no k3d.
5. **"Ainda não sei, e é assim que eu descobriria"** é uma resposta forte. Exemplos: teste de carga, avaliação no Kyma, dataset de calibração.

## Números para saber de cor

| Fato | Valor | Fonte |
|---|---|---|
| Conectores | 10 (5 famílias SAP + 4 SaaS + APIM) | `packages/core/src/app/connectors/__init__.py` |
| Canais | REST síncrono/assíncrono, webhook CloudEvents, AMQP 1.0, MCP, A2A | cap. 07 |
| Regras | 28 (22 em código + 6 da SKOS) | `packages/core/src/app/agent/rules.py`, `packages/core/src/app/ontology/error_codes.ttl` |
| Modelo canônico | `qwen3.6:35b-a3b`, 17/17 no promptfoo | `data/eval/promptfoo_baseline.json` |
| Reranker | `mmarco-mMiniLMv2-L12-H384-v1`; n=90, Hit@1 0,978, sem diferença significativa | `docs/RERANKER_BENCHMARK.md` |
| Testes / cobertura | 1.943 / 84 % (piso de 80 %) | Auditoria R5 |
| Quality gates | 23 | `scripts/quality_gate.py` |
| Decisões | ~90 DAs → 21 ADRs | `docs/DECISOES_DE_ARQUITETURA.md`, `docs/dossier/adr/` |
| Prova em Kubernetes | k3d: rollout, probes, 401, diagnósticos por regra e por LLM, HPA de 1 para 2 | `docs/EVIDENCIA_K3D_2026-10-18.md` |
| Latência do LLM local | ~22 s em média por caso do promptfoo (sequencial) | `data/eval/promptfoo_qwen36_results.json` |
| Concorrência | 4 diagnósticos por pod; HPA de 2 a 6 | `packages/core/src/app/agent/graph.py`, `deploy/kyma/hpa.yaml` |

# Nível 2 — Perguntas de Arquitetura de Solução

## P2.1 — Explique a arquitetura.

**Resposta curta.** É um monólito modular com um pipeline agêntico determinístico. Cinco canais alimentam uma máquina de estados LangGraph: supervisor → conector → recuperação → especialista → relatório. O especialista roda o rule engine, depois uma checagem de evidência, depois (só se justificado) uma chamada ReAct limitada ao LLM por um único AI Gateway, e por fim os guardrails. Tudo em volta do LLM é código. Serviços opcionais (Postgres, Redis, Neo4j, Langfuse) acrescentam capacidades sem serem obrigatórios para rodar.

**Resposta aprofundada.**
- **Borda:** REST, eventos, MCP, A2A, admin; uma credencial por superfície; rate limits; bulkhead de 4 por pod.
- **Orquestração:** `run_diagnosis` com controle de admissão e watchdog de 180 s; a forma do grafo é decidida uma vez, na construção (GraphRAG ligado ou desligado).
- **Conhecimento:** Qdrant híbrido (denso + BM25, RRF), rerank com cross-encoder, admissão calibrada, fallback para a biblioteca de referência.
- **Raciocínio:** 28 regras; pré-checagem de escalonamento; personas; prompt versionado; saída estruturada.
- **Plano de controle de IA:** política sensibilidade × origem real, orçamento por diagnóstico, circuit breakers, failover tipado, medição real de consumo.
- **Camada de confiança:** lista de evidências com nível de confiança, duas confianças, motivo do escalonamento, explicação XAI, aviso de IA.
- **Persistência:** proveniência do incidente (Postgres opcional), evidência cifrada com Fernet.

**Racional.** O LLM é o componente menos confiável, então ele fica cercado: um ponto de chamada, um gateway, verificações antes e depois.

**Trade-offs.** Uma unidade de deploy significa não escalar cada etapa de forma independente; mas as etapas compartilham estado e são sequenciais de qualquer jeito.

**Evidência.** cap. 04 (grafo gerado a partir do código), ADR-001, `packages/core/src/app/agent/graph.py::build_graph`.

**Próximas perguntas.** "Por que um monólito?" (P2.2) · "Por que LangGraph?" (P3.2)

---

## P2.2 — Por que você escolheu essa arquitetura?

**Resposta curta.** Porque os requisitos eram auditabilidade, reprodutibilidade, baixo custo para erros conhecidos, deploy sem SAP AI Core e operação por uma pessoa. Uma máquina de estados determinística num único deployable atende os cinco. Microsserviços teriam acrescentado modos de falha distribuídos sem ganho de escala, e um agente autônomo teria tornado comportamento e custo imprevisíveis.

**Racional.** As decisões que precisam ser idênticas a cada repetição (roteamento, regras, evidência, escalonamento, política de dados) são código. A única coisa que regra não faz, explicar incidentes novos, é delegada ao LLM com restrições.

**Evidência.** ADR-001 (tabela de critérios); cap. 05 §5.1.

**Próximas perguntas.** "Quando você dividiria?" → quando uma etapa precisar de escala ou runtime próprios, por exemplo reranker em GPU ou uma camada de inferência compartilhada (critérios de revisão da ADR-001).

---

## P2.3 — Que alternativas você avaliou?

**Resposta curta.** Cinco famílias. (1) Microsserviços por etapa. (2) Um agente LLM autônomo planejando as próprias ferramentas. (3) Só regras ou workflow. (4) AIOps em SaaS ou uma construção totalmente nativa no SAP AI Core. (5) A escolhida: pipeline determinístico com LLM limitado. Dentro do desenho, muitas alternativas de componente estão registradas no log de decisões, como modelos comparados no promptfoo, `aiormq` trocado por qpid-proton, soberania por rótulo × por origem, e threshold antes × depois do reranker.

**Por que não nativo no AI Core.** Exige BTP mais HANA Cloud, o que exclui justamente o segmento de ECC on-premise e sem orçamento para o qual o produto existe. Ele continua alcançável: o Generative AI Hub poderia virar mais uma origem atrás do gateway.

**Evidência.** Alternativas da ADR-001; ADR-007; ADR-005; ADR-013; ADR-008.

**Próximas perguntas.** "Qual alternativa chegou mais perto?" → pgvector em vez de Qdrant (ADR-009); eu reconsideraria se consolidar bancos virasse prioridade.

---

## P2.4 — Quais são os principais trade-offs arquiteturais?

**Resposta curta.** Cinco:
1. **Determinismo em vez de autonomia:** previsível e auditável, menos flexível para investigações novas.
2. **Contexto top-1 em vez de recall:** citação verificável, mas sem raciocínio sobre vários documentos.
3. **Soberania fail-closed em vez de disponibilidade:** algumas requisições falham em vez de vazar.
4. **Infraestrutura opcional em vez de garantias:** "clone e rode", mas garantias mais fracas sem Redis/Postgres.
5. **Recomendar em vez de agir:** nenhum risco operacional, mas sem remediação automática.

**Evidência.** ADR-001, ADR-008, ADR-013, ADR-019, ADR-011 (tabelas de trade-off).

**Próximas perguntas.** "Qual trade-off você revisitaria primeiro?" → o contexto top-1, quando a base for grande o bastante para medir o ganho de vários trechos (TD-09).

---

## P2.5 — Desenhe o deploy.

**Resposta curta.** Uma imagem, dois papéis (API e worker RQ). No Kyma: APIRule → Service → pods da API (HPA de 2 a 6), um worker, ConfigMap e Secret, com Qdrant e Redis provisionados à parte e o LLM externo (OpenAI como primário, Azure OpenAI na allowlist para dado confidencial). Localmente são perfis do Compose; no k3d, a mesma base do Kyma com um overlay que acrescenta Qdrant e Redis.

**Trade-offs.** O perfil Kyma hoje não tem Postgres, então não há trilha de auditoria lá; é a primeira coisa a acrescentar num piloto.

**Evidência.** cap. 04 §4.6; `deploy/kyma/`; `deploy/local/`.

---

## P2.6 — Qual é o princípio arquitetural mais importante do IIC?

**Resposta curta.** *Evidência em vez de autoavaliação.* A confiança declarada pelo LLM nunca é aceita sozinha. A confiança é limitada pelo que o pipeline observou, a fonte citada precisa ter sido recuperada, e o escalonamento é decidido a partir de fatos observáveis. Todo o resto decorre disso.

**Evidência.** invariante 4; `packages/core/src/app/agent/nodes.py::_assemble_evidence`; `packages/core/src/app/agent/escalation.py::compute_escalation_signal`.

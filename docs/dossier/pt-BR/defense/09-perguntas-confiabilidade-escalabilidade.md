# Nível 9 — Perguntas de Confiabilidade e Escalabilidade

## P9.1 — Qual é o seu maior ponto único de falha (SPOF)?

**Resposta curta.** No perfil local, o host único de inferência. No Kyma, a réplica única do worker e o Redis externo único. Há mitigações (fallback para nuvem respeitando a política, fallbacks quando o Redis é opcional), mas as correções reais são um segundo nó de inferência ou um endpoint gerenciado, autoescala dos workers, e Redis gerenciado com réplica. Do ponto de vista organizacional, o maior SPOF sou eu; a documentação baseada em evidência e os gates são a mitigação do bus factor.

**Evidência.** cap. 16 §16.4.

---

## P9.2 — Como a solução se recupera de falhas?

**Resposta curta.** Por classe:
- Falhas transitórias de LLM ou conector: circuit breakers com cooldown, backoff e failover para providers elegíveis.
- Pods travados: reinício, com o readiness mantendo-os fora da rotação.
- Eventos que falham: claim de idempotência liberado, RQ tenta 3 vezes e depois vai para a DLQ; no AMQP, reentrega e depois a DMQ do broker.
- Estado: a camada curada do Qdrant se reconstrói a partir do Git; o Postgres precisa de backup, que ainda não existe.

---

## P9.3 — O que acontece quando o banco de dados fica indisponível?

**Resposta curta.** O diagnóstico continua sendo devolvido. A persistência é best-effort, então aquele incidente simplesmente não é registrado. As funções de admin e de registro ficam indisponíveis. Se o registro gerenciado (`LLM_REGISTRY_DB`) for a fonte da configuração de modelos, a política falha fechado em vez de adivinhar.

---

## P9.4 — O que acontece quando o serviço de IA fica indisponível?

**Resposta curta.** O circuito abre depois de 3 falhas de transporte em 30 s, depois vem o backoff e o próximo provider elegível. Se nenhum for elegível para a sensibilidade daquele dado, há um erro explícito. As respostas do rule engine não são afetadas. Classes não reprocessáveis (limite de contexto, orçamento esgotado, validação) param na hora, em vez de queimar tentativas.

---

## P9.5 — O que acontece com 10× o volume?

**Resposta curta.** Com 10 mil incidentes por dia, picos de uns 70 por minuto e cerca de metade precisando do LLM, o **host local de inferência satura primeiro** (cerca de 11 diagnósticos por minuto a cada 4 vagas, a ~22 s cada), seguido do worker único. A arquitetura já oferece HPA até 6 pods, nivelamento por fila e fallback para nuvem para dado público. Para dar conta: autoescalar workers pela profundidade da fila, acrescentar capacidade de inferência (um segundo nó ou um endpoint cloud na allowlist para dado confidencial) e definir SLOs.

**Evidência.** cap. 15 §15.2–§15.4 (valores derivados, premissas explícitas).

---

## P9.6 — E com 100×? E 1.000×?

**Resposta curta.**
- **100×:** o problema vira capacidade e custo de LLM (~150 milhões de tokens por dia). A resposta é **deduplicar tempestades de alertas antes de diagnosticar** (impressão digital = interface + identificador + código de erro + janela de tempo; diagnostica uma vez por grupo e distribui a resposta), mais uma camada de inferência dedicada (vLLM), o reranker como serviço, `incidents` particionada e cache semântico.
- **1.000×:** um milhão de diagnósticos por dia é ruído, não diagnóstico. A arquitetura passa a ter uma camada de correlação sobre o broker de eventos, particionada por sistema e por tenant, e o IIC diagnostica **problemas distintos**, não eventos.

**Autocrítica.** São números derivados. Ainda não há teste de carga registrado, e é a primeira coisa que eu rodaria.

---

## P9.7 — Sua arquitetura não escala. Prove que estou errado.

Ver **P11.6** nas perguntas de desafio.

---

## P9.8 — Quais são o RTO e o RPO?

**Resposta curta.** Ainda não estão definidos, e não há backups, o que eu declaro como lacuna. Proposta para um piloto: conhecimento curado com RPO 0 (está no Git) e RTO abaixo de 30 minutos, via reindexação; registros operacionais (Postgres) com RPO de 1 h usando PITR e RTO abaixo de 4 h; Redis tratado como efêmero.

**Evidência.** cap. 16 §16.5.

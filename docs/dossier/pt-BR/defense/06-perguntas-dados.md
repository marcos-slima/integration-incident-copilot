# Nível 6 — Perguntas de Dados

## P6.1 — Por que esse banco de dados?

**Resposta curta.** PostgreSQL. O registro de modelos e o ledger de orçamento precisam de transações ACID, e o histórico de contratos precisa de garantia append-only **imposta pelo banco** (um trigger). Os dashboards do Grafana são SQL sobre as mesmas tabelas, e as 45 consultas são validadas no CI contra um banco recém-migrado. Ele também é opcional: sem `DATABASE_URL`, o IIC roda e simplesmente não registra.

**Trade-offs.** A correlação entre incidentes, sistemas e contratos é lógica, não imposta por chave estrangeira, para que um incidente possa ser registrado mesmo com o catálogo incompleto.

**Evidência.** ADR-004; migration 011; CI `migrations_and_dashboards`.

---

## P6.2 — Por que não usar o PostgreSQL também para vetores (pgvector)?

**Resposta curta.** Foi a alternativa mais próxima. Escolhi o Qdrant porque ele funde vetores densos e esparsos (BM25) no servidor, numa só consulta, e códigos de erro exatos precisam do lado esparso. Com pgvector eu precisaria de uma estratégia léxica separada e amarraria a disponibilidade da recuperação ao banco de registros. Se consolidar bancos virasse prioridade, eu revisitaria, com `tsvector` para a parte léxica.

**Evidência.** ADR-009 (tabela de critérios).

---

## P6.3 — Por que armazenamento vetorial?

**Resposta curta.** Incidentes são descritos em linguagem natural, em português e inglês, com paráfrases ("SM59 não conecta" ≈ "RFC connection refused"). Vetores densos capturam o sentido, o BM25 captura os códigos, e o reranker julga o par. Só busca por palavra-chave perde paráfrases; só vetores borram códigos.

---

## P6.4 — Qual é a estratégia de retenção?

**Resposta curta.** Parcial, e eu aponto isso como lacuna:
- Chaves de idempotência e tarefas A2A: 24 h.
- Feedback da ontologia: 7 dias.
- Hipóteses não verificadas do GraphRAG: podadas; as verificadas nunca são apagadas.
- Tabelas de `incidents` e de consumo: hoje **sem limite**.

Para um piloto, eu definiria 13 meses online e depois arquivamento ou exclusão por job, mais backups com PITR. No Brasil isso também precisa conversar com a política de retenção exigida pela LGPD.

**Evidência.** cap. 08 §8.6; TD-22.

---

## P6.5 — Como a camada de dados escala?

**Resposta curta.** O Qdrant escala com shards e réplicas; a base curada é pequena e a camada de referência tem ~29 mil trechos. No Postgres é um insert por diagnóstico, então em volume se particiona `incidents` por mês. O Redis guarda chaves de coordenação de vida curta. O problema real de escala em 100× não é armazenamento: é **deduplicar tempestades de alertas antes de diagnosticar**.

**Evidência.** cap. 15 §15.4.

---

## P6.6 — Como você protege os dados armazenados?

**Resposta curta.**
- Descrições são redigidas antes de persistir.
- A evidência (`evidence_json`) e as credenciais de LLM são cifradas com Fernet.
- A aplicação se recusa a subir com banco configurado e sem chave mestra.
- O Grafana lê por um papel somente leitura.
- Os checkpoints são redigidos antes do `put`.

**Autocrítica:** a chave mestra deveria vir de um KMS externo, e existe uma coluna `llm_credentials_master_key` em `llm_runtime_config` que precisa ser removida (TD-14).

**Evidência.** ADR-013; `packages/core/src/app/main.py::_ensure_evidence_key_configured`.

---

## P6.7 — O que acontece se você trocar o modelo de embedding?

**Resposta curta.** Mudam a dimensão dos vetores e a escala dos scores (768-d no `nomic-embed-text` × 384-d no `bge-small`). Uma guarda de identidade de embedding e um manifesto de índice detectam a divergência, em vez de devolver vizinhos errados; aí se reindexa, o que é idempotente graças aos IDs determinísticos. Thresholds medidos para um modelo (por exemplo 0,665) precisam ser medidos de novo, dependência que eu deixo explícita.

**Evidência.** `packages/core/src/app/rag/embedding_guard.py`; DA-45; TD-08.

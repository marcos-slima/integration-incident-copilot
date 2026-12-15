# Nível 4 — Perguntas de Integração

## P4.1 — Por que síncrono em alguns canais e assíncrono em outros?

**Resposta curta.** Síncrono onde alguém está esperando: uma pessoa na UI ou a chamada de ferramenta de um agente. Assíncrono onde há rajadas e ninguém espera: monitores e brokers. Uma cascata de falhas de integração pode disparar centenas de eventos em segundos. No caminho síncrono isso esbarraria no limite de 10/min e no bulkhead de 4 vagas; no assíncrono, a fila RQ absorve, com retries e DLQ.

**Resposta aprofundada.** `/diagnose/async` e o webhook de eventos devolvem 202 com um `job_id`. O worker roda `run_diagnosis`; o RQ tenta 3 vezes (10/60/300 s) e depois estaciona o job no `FailedJobRegistry`. O consumo AMQP usa crédito manual, MODIFIED para reentrega e REJECTED para a DMQ do broker após 3 tentativas. O A2A também tem modo não bloqueante com `tasks/get`.

**Evidência.** ADR-005; `packages/core/src/app/queue.py::enqueue_incident_event`; `packages/core/src/app/events/amqp_consumer.py`.

**Próximas perguntas.** "E se o Redis cair?" → a API assíncrona devolve 503; o webhook só cai para tarefas em background no próprio processo em desenvolvimento (não durável, documentado).

---

## P4.2 — Como você trata falhas nos sistemas de origem?

**Resposta curta.** Conectores nunca lançam exceção. Uma falha vira `ConnectorResult(status="error", is_fallback=True)`, que a camada de evidência trata como dado **simulado**, com teto de confiança em 0,4. Um circuit breaker por sistema (5 falhas / 30 s, compartilhado via Redis) para de martelar um sistema fora do ar. Só erros de disponibilidade (5xx, 429, rede) contam; 401/403 nunca abrem o circuito, porque credencial errada não é indisponibilidade.

**Evidência.** `packages/core/src/app/connectors/base.py::circuit_breaker_guard`; `tests/test_connector_circuit_breaker.py`; ADR-003.

---

## P4.3 — Como você garante idempotência?

**Resposta curta.** Pela chave do evento `(source, id)`. A primeira entrega reivindica a chave no Redis com `SET NX` e um lease de processamento; no sucesso ela é marcada como concluída por 24 horas; na falha é liberada, para que a nova tentativa reprocesse. O `job_id` do RQ é um segundo nível. Resultado: um diagnóstico por evento, mesmo com entrega at-least-once.

**Trade-offs.** Com o Redis indisponível, ele falha *aberto*: prefere um diagnóstico duplicado a perder um evento. O código registra um aviso quando há várias réplicas sem Redis.

**Evidência.** `packages/core/src/app/events/idempotency.py::is_duplicate`, `packages/core/src/app/events/idempotency.py::mark_completed`; `tests/test_idempotency.py`; UC-07.

**Próximas perguntas.** "O diagnóstico em si é idempotente?" → é somente leitura, então um duplicado custa inferência mas não altera nada nos sistemas de origem.

---

## P4.4 — Como você correlaciona um incidente entre sistemas?

**Resposta curta.** Hoje, com três chaves:
- `incident_id`, gerado uma vez por execução, devolvido, persistido e usado como thread do HITL.
- O `trace_id` do Langfuse, devolvido e persistido.
- O `(source, id)` do CloudEvents.

Incidentes são ligados ao catálogo de sistemas pela `system_key`, que falha fechado quando há ambiguidade (DA-50). **Lacuna:** não há propagação de `traceparent` W3C, então os traces não se juntam aos do CPI ou do ITSM. É a primeira melhoria de observabilidade que eu faria.

**Evidência.** `packages/core/src/app/agent/graph.py::run_diagnosis`; DA-50; cap. 14 §14.3.

---

## P4.5 — Por que CloudEvents e AMQP 1.0?

**Resposta curta.** CloudEvents é o envelope que o SAP Event Mesh usa no push por webhook, e é neutro em relação a fornecedor. AMQP 1.0 é o protocolo nativo do Solace / Advanced Event Mesh. Aprendi a parte do protocolo do jeito difícil: o primeiro consumidor usava `aiormq`, que fala AMQP 0.9.1. O handshake TLS funcionava, mas nada era consumido. A lição que guardo: valide uma integração numa operação de dados, não no handshake.

**Evidência.** DA-40; ADR-005.

---

## P4.6 — Onde o IIC fica em relação ao Integration Suite, Event Mesh, APIM e Cloud ALM?

**Resposta curta.** O IIC complementa; ele não é middleware.
- **Integration Suite / CPI:** fonte de fatos (conector OData) e de eventos de incidente.
- **Event Mesh / AEM:** o canal de eventos.
- **APIM:** fonte de análises de throttling e autenticação.
- **Cloud ALM:** o centro de detecção; o IIC responde *por que* e *o que fazer*.
- **Kyma:** o runtime.
- **Joule:** um agente que pode chamar o IIC via A2A/MCP.

**Evidência.** cap. 07 §7.4.

**Próximas perguntas.** "Por que não construir como um iFlow?" → o CPI é o lugar errado para recuperação, governança de LLM e pontuação de evidência, e a ferramenta passaria a depender do middleware que ela diagnostica.

---

## P4.7 — Como você se protege de mudanças de contrato nas APIs SAP?

**Resposta curta.** Detecção de drift no `$metadata` OData. O contrato é normalizado e recebe um hash canônico, depois é comparado com uma linha de base append-only (protegida por trigger) e classificado como breaking ou aditivo. Só mudanças breaking abrem incidente, por um único ponto de emissão. Se o SAP estiver inacessível, o estado é `unverified`, que nunca abre incidente nem mexe na linha de base.

**Evidência.** `packages/core/src/app/contracts/diff.py::diff_contracts`; `tests/test_contracts_e2e.py`; DA-52; UC-09.

---

## P4.8 — Quantos conectores estão validados contra sistemas reais?

**Resposta curta.** Quatro:
- ServiceNow, numa Personal Developer Instance.
- Salesforce, numa Developer Edition.
- CAP, num trial do BTP.
- RFC, só o logon, contra o ABAP Cloud Developer Trial.

Os demais rodam em modo demo com respostas reais gravadas dos fornecedores. O esquema do APIM é especulativo e o PO usa uma API não pública. Digo isso logo de início, e o `/health` mostra o modo real de cada conector.

**Evidência.** `docs/en/CONNECTORS.md`; `packages/core/src/app/connectors/__init__.py::connector_status`.

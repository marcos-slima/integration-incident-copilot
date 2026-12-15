# Nível 3 — Perguntas de Arquitetura de Software

## P3.1 — Por que essa estrutura de aplicação?

**Resposta curta.** É organizada em camadas por papel: interface → aplicação (grafo do agente, fila, serviços) → serviços de domínio (RAG, controle de LLM, contratos, redação) → adaptadores de infraestrutura (conectores, banco, métricas, configuração). O diagnóstico é uma funcionalidade alcançada por vários canais, então agrupar por papel mantém cada canal fino. MCP, A2A e o consumidor de eventos só montam um `IncidentRequest` e chamam `run_diagnosis`.

**Trade-offs.** As camadas são convenção, não regra imposta: não há import-linter; o mypy cobre 9 módulos (IIC-AUD-316). Alguns módulos cresceram muito (`nodes.py`, ~1,6 mil linhas).

**Evidência.** cap. 06 §6.2; árvore `packages/core/src/app/`.

**Próximas perguntas.** "Como você imporia isso?" → contrato de import-linter mais mypy/pyright no CI (cap. 12 §12.8).

---

## P3.2 — Por que LangGraph e não Python puro, ou outro orquestrador?

**Resposta curta.** O pipeline *é* uma máquina de estados, e o LangGraph a torna explícita: estado tipado, arestas condicionais, forma definida na compilação, checkpointing para human-in-the-loop (`interrupt` / `Command(resume)`), e uma estrutura da qual consigo gerar e testar o diagrama. Com Python puro eu teria de construir à mão o mecanismo de checkpoint e retomada do HITL.

**Trade-offs.** Instabilidade de API no ecossistema LangChain, que mitigo com lock file e superfície de uso pequena; os nós são funções comuns, então migrar para outro orquestrador levaria dias, não meses.

**Alternativas / por que não.** Temporal ou Airflow são para workflows longos e seriam pesados de operar para transações de segundos. Um loop próprio significaria reinventar o checkpointing.

**Evidência.** `packages/core/src/app/agent/graph.py`; DA-69/75; `tests/test_diagramas.py`.

---

## P3.3 — Que padrões de projeto você usou, e por quê?

**Resposta curta.**
- **Máquina de estados** (fluxo de controle).
- **Registry + Strategy** (conectores, skills).
- **Chain of responsibility** (regra → escalonamento → LLM → guardrails).
- **Facade** (o AI Gateway como ponto único de entrada no LLM).
- **Policy engine** (elegibilidade primeiro, pontuação depois).
- **Circuit breaker** e **bulkhead** (resiliência).
- **Idempotent consumer** (eventos).
- **Repository** (persistência).
- **Value objects imutáveis** (`EscalationDecision`, `ConnectorResult`, `RoutingDecision`).
- **Null object** (fallbacks graciosos).

Cada um resolve um problema concreto; nenhum está ali de enfeite.

**Resposta aprofundada: o que eu escolheria explicar.** As duas fases do policy engine. As restrições rígidas (soberania, capacidade, circuito, orçamento) eliminam candidatos; só então as preferências (custo, latência) ordenam os que sobraram. Assim é impossível um provider barato "ganhar na pontuação" de uma regra de proteção de dados.

**Evidência.** cap. 06 §6.4; `packages/core/src/app/llm/routing.py::evaluate_routing`.

---

## P3.4 — Como o acoplamento é controlado?

**Resposta curta.** Com contratos estáveis nas bordas que mudam:
- `ConnectorResult` para todo sistema.
- O `BaseChatModel` do LangChain para todo LLM.
- Uma interface de embedding para Ollama ou fastembed.
- `IncidentRequest`/`DiagnosisResponse` para todo canal.
- Contratos de skill em YAML para as capacidades.

O núcleo nunca importa um SDK de fornecedor diretamente, só dentro do respectivo adaptador.

**Trade-offs.** As configurações são um singleton global em vez de injetadas. É mais simples num monólito, mas os testes precisam de fixtures para isolá-lo (TD-04).

**Evidência.** `packages/core/src/app/connectors/base.py`, `packages/core/src/app/llm/factory.py`, `packages/core/data/skills/`.

---

## P3.5 — Como a extensibilidade é obtida?

**Resposta curta.** Acrescentar um conector é uma classe mais uma entrada no registro, e depois ligar nove superfícies; um gate quebra o build se faltar alguma. Acrescentar um domínio é uma skill em YAML mais uma persona. Acrescentar uma origem de LLM é configuração (registro ou `.env`) sob a mesma política. Acrescentar uma regra é dado na taxonomia SKOS ou uma entrada de regra.

**Evidência.** DA-59 (checklist das 9 superfícies), gate `connector_reachable`, DA-63.

**Próximas perguntas.** "O que mais quebra ao estender?" → esquecer uma superfície. É exatamente por isso que o gate existe.

---

## P3.6 — Como você trata erros?

**Resposta curta.** Por classe:
- Entrada inválida → 422 apontando o campo.
- Autenticação → 401 e contadores contra força bruta.
- Capacidade → 503 + `Retry-After`.
- Infraestrutura fora → a funcionalidade degrada.
- Falha de transporte do LLM → circuito, backoff, fallback elegível.
- Erro de aplicação do LLM → propaga, nunca é mascarado.
- Violação de política → erro explícito.
- Erro inesperado → o cliente recebe só um `error_id`.
- Falha de persistência → registrada em log; o diagnóstico é devolvido mesmo assim.

**Racional.** Indisponibilidade deve degradar; bug deve aparecer.

**Evidência.** cap. 06 §6.6; ADR-020.

---

## P3.7 — O código é limpo? Onde não é?

**Resposta curta.** Os contratos centrais são limpos, mas eu mesmo aponto a dívida:
- `nodes.py` mistura guardrails, evidência, busca web e XAI.
- As rotas de admin e o módulo de quality gates são grandes.
- Não há verificador de tipos.
- Algumas funcionalidades entraram como módulos antes de serem ligadas de ponta a ponta: o validador NER (DA-80) e as tabelas de rollback (DA-82).

Tudo isso está num registro de dívida técnica com gatilhos de pagamento.

**Evidência.** cap. 18, TD-01…TD-12.

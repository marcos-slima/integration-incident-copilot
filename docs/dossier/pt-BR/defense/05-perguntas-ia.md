# Nível 5 — Perguntas de IA

## P5.1 — Por que esse LLM?

**Resposta curta.** O `qwen3.6:35b-a3b` é um MoE de pesos abertos (35B no total, ~3B ativos, contexto de 128k). Passou em 17 de 17 casos na minha suíte promptfoo sobre o pipeline real (2026-10-13), e cabe na memória local junto com o modelo de embedding e o reranker. A regra de seleção importa mais que o modelo: os candidatos são comparados no pipeline completo, não isolados, e uma falha reproduzível no caso crítico desclassifica o modelo, seja qual for a média.

**Resposta aprofundada: a história que eu contaria.**
- O `qwen3:30b-a3b` perdeu para o `qwen2.5-coder:32b` porque vinculava um documento mesmo quando nada correspondia (DA-4).
- O `qwen3.6` foi **rejeitado** uma vez: falhou no caso crítico 3 de 3 vezes, com JSON inválido (DA-8).
- O `qwen3-coder-next` empatou em 10/10, mas com 51 GB causou falta de memória (DA-12).
- Depois que o prompt e o caminho de saída estruturada evoluíram, o `qwen3.6` passou em 17/17 e virou o modelo canônico (DA-92).

A decisão de modelo é revisitada com o mesmo método, não fica congelada.

**Trade-offs.** Menos capacidade bruta que os modelos de fronteira; 17 casos são uma suíte de regressão, não um benchmark com poder estatístico. O modelo cloud usado no Kyma (`gpt-4o-mini`/Azure) **ainda não foi avaliado**, e um gate emite aviso sobre isso.

**Evidência.** `data/eval/promptfoo_baseline.json`; ADR-007.

---

## P5.2 — Por que RAG?

**Resposta curta.** Três motivos:
1. **Atualização:** edita o playbook, reindexa, pronto.
2. **Rastreabilidade:** a resposta cita uma fonte recuperável, e eu *verifico* se a fonte citada foi de fato recuperada.
3. **Realidade dos dados:** 15 playbooks curados bastam para RAG e estão longe de bastar para treinar um modelo.

**Resposta aprofundada: o desenho do RAG.**
- Híbrido denso + BM25, porque códigos de erro como "IDoc status 51" precisam de token exato.
- Um cross-encoder multilíngue reordena **todos** os candidatos.
- Após o rerank, a admissão usa a sigmoide do reranker quando disponível e o cosseno denso no fallback.
- O trecho top-1 vai para o prompt.
- Fallback para a biblioteca de referência com threshold medido.

Cada um desses itens é a correção de um defeito real: mistura de contexto, threshold aplicado antes do reranker, logits truncados, e um threshold justificado por um corpus que nunca existiu.

**Evidência.** ADR-008; `packages/core/src/app/rag/retriever.py`.

---

## P5.3 — Por que não fine-tuning?

**Resposta curta.** Ainda não existe dataset rotulado de incidente → diagnóstico verificado, conhecimento embutido por fine-tuning não pode ser citado nem verificado, e cada troca de modelo base exigiria retreinar. Fine-tuning passa a fazer sentido **depois**, para aderência a formato e estilo de um modelo local pequeno, treinado com diagnósticos verificados (`diagnosis_correct=true`). Seria um complemento ao RAG, não um substituto.

**Evidência.** cap. 09 §9.5.

---

## P5.4 — Como você mitiga alucinações?

**Resposta curta.** Em camadas, todas em código:
1. Regras respondem os erros conhecidos sem LLM.
2. Evidência fraca vai para uma pessoa **antes** de o LLM ser chamado.
3. Contexto top-1 evita misturar documentos.
4. Confiança limitada pela evidência (`≤ evidência + 0,25`; 0,4 com dado de fallback; 0,3 sem contexto).
5. Fonte citada que não foi recuperada é anulada, a confiança cai para 0,3 e o escalonamento é marcado como `abstained`.
6. Duas confianças na resposta: o que o modelo disse e o que o pipeline calculou.

**Evidência.** `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada`; armadilhas de guardrail no promptfoo; cap. 09 §9.7.

**Próximas perguntas.** "Ele ainda pode alucinar?" → sim, dentro de um documento recuperado, por exemplo um passo errado do playbook certo. Por isso as respostas são recomendações com fontes, e por isso existe o ciclo de verificação.

---

## P5.5 — Como você valida as respostas da IA?

**Resposta curta.** Na estrutura: esquema Pydantic para a saída estruturada, mais uma cadeia de fallback se o parse falhar. No conteúdo, com checagens determinísticas: a fonte citada precisa estar entre as recuperadas, e a confiança tem teto. Na operação: sinal de escalonamento a partir de fatos observáveis, revisão humana, e o `/verify` para registrar se o diagnóstico estava certo. Offline: promptfoo sobre o pipeline real e métricas de IR na recuperação.

**Evidência.** `packages/core/src/app/agent/state.py::DiagnosisModel`; `packages/core/src/app/agent/nodes.py::_apply_confidence_guardrails`; DA-28/50.

---

## P5.6 — O que acontece quando a IA erra?

**Resposta curta.** Normalmente o sistema já sinalizou confiança baixa, porque a confiança acompanha a evidência. Nada é executado automaticamente; o analista vê as fontes e os níveis de confiança, e o aviso de IA é obrigatório. Quando o analista verifica, ficam registrados `diagnosis_correct=false` e a causa raiz real, o que alimenta o KPI de acurácia e, com GraphRAG, os prompts futuros como fato **verificado**.

---

## P5.7 — Como você previne prompt injection?

**Resposta curta.** Defesa em profundidade:
- Toda entrada não confiável (descrição, logs, payload, dados do conector, trechos do RAG, resultados da web) é normalizada, padrões de injeção são neutralizados, caracteres invisíveis removidos, dados pessoais redigidos, e o bloco é delimitado como dado.
- A defesa **estrutural** é a mais forte: o LLM não tem ferramentas de escrita, os conectores são chamados pelo código e não pelo modelo, e a única ferramenta que o modelo chama é uma busca web controlada por política.

Uma injeção bem-sucedida, no pior caso, produz uma recomendação ruim, que os guardrails limitam.

**Evidência.** `packages/core/src/app/agent/nodes.py::sanitize_untrusted_input`; `tests/test_prompt_injection.py`, `tests/test_web_search_injection.py`; ADR-011.

**Próximas perguntas.** "Listas de padrões são incompletas." → concordo; por isso o desenho somente leitura é o controle de verdade.

---

## P5.8 — O que acontece se o LLM ficar indisponível?

**Resposta curta.** Falhas de transporte abrem o circuito do provider, aplicam backoff e tentam o próximo provider **elegível**. A elegibilidade é decidida pela sensibilidade do dado e pela origem real do provider, então dado confidencial nunca cai para uma nuvem fora da allowlist; nesse caso a requisição falha de forma explícita. As regras continuam respondendo os erros conhecidos; falhas não reprocessáveis (limite de contexto, orçamento) param na hora.

**Evidência.** `tests/test_llm_gateway.py`; ADR-020; DA-68.

---

## P5.9 — Que parte é determinística e que parte é probabilística?

**Resposta curta.** Probabilístico: a narrativa (causa raiz, passos, fonte citada) e, se habilitada, a decisão de usar busca web. Determinístico: todo o resto, incluindo validação, sensibilidade, roteamento, conectores, recuperação, regras, escalonamento, escolha de provider, guardrails, evidência e persistência. A recuperação usa modelos, mas sem amostragem, então é reproduzível.

**Evidência.** cap. 09 §9.1.

---

## P5.10 — Por que um agente? Por que ReAct?

**Resposta curta.** A autonomia fica restrita a uma decisão: se é preciso contexto externo de uma fonte web aprovada para explicar um erro desconhecido. É limitada a 8 passos com uma ferramenta. Sem fonte aprovada, o nó vira uma única chamada estruturada ao LLM. O roteamento, de propósito, **não** é agêntico, porque o código decide isso melhor.

**Evidência.** ADR-010; `packages/core/src/app/agent/nodes.py::_web_search_allowed`.

---

## P5.11 — Como você avalia a IA ao longo do tempo?

**Resposta curta.**
- Gate de digest do prompt: qualquer mudança no prompt obriga uma reavaliação.
- Linha de base do promptfoo por modelo.
- Métricas de IR do RAG no CI, contra um Qdrant real.
- Um invariante estatístico no reranker (McNemar). Ele mostrou, com n=90, que nenhum candidato é significativamente melhor, o que me diz que o corpus de benchmark está fácil demais e é o próximo a melhorar.
- Online, o ciclo de verificação e os scores no Langfuse.

**Evidência.** gates `prompt_digest_measured`, `reranker_invariant`, `deployed_model_evaluated`; ADR-018.

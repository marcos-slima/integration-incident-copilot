# Perguntas de Custo

## P10.1 — Quanto custa um diagnóstico?

**Resposta curta.** Depende principalmente de **quantas vezes o LLM é chamado**, não de qual modelo:
- Respostas do rule engine custam zero token.
- Casos com evidência fraca vão para uma pessoa sem chamada ao LLM.
- Inferência local tem custo marginal de token igual a zero.
- Custo em nuvem = tokens × preço, medido pelo consumo real informado pelo provider e gravado por incidente (`cost_usd`).

O número com que eu me comprometeria depois de um piloto é o p95 do custo por incidente; a rede de segurança é um orçamento de USD 1,00 por diagnóstico.

**Resposta aprofundada.** Custo por incidente = parcela de infraestrutura + P(caminho com LLM) × Σ tokens × preço. Cada ponto percentual de deflexão determinística tira custo de LLM de forma linear. Por isso o rule engine e o gate de revisão humana antes do LLM são funcionalidades de custo tanto quanto de qualidade.

**Evidência.** cap. 17; ADR-021; `packages/core/src/app/llm/budget.py`.

---

## P10.2 — Como você impede um agente descontrolado de queimar o orçamento?

**Resposta curta.** Cada diagnóstico abre um orçamento. Antes de cada chamada, o custo estimado (tokens via `cl100k_base` × preço do registro) vezes 1,25 (reserva) precisa caber no que resta, senão aquele candidato fica inelegível. Depois da chamada, cobra-se o consumo real. O ReAct é limitado a 8 passos; classes de falha não reprocessáveis param na hora; há limites mensais de tokens por modelo no registro.

**Autocrítica.** Sem preços reais no registro, um padrão fixo de USD 0,01 por mil tokens superestima os modelos cloud pequenos e pode rejeitá-los indevidamente. Em produção é preciso carregar os preços reais.

---

## P10.3 — Local, nuvem ou SAP AI Core: o que é mais barato?

**Resposta curta.** Compare custos medidos da carga, amortização de hardware,
energia, operação e preços contratados. A comparação comercial anterior foi
removida; não há ponto de equilíbrio nem ranking de custos validados entre
inferência local, APIs de nuvem e SAP AI Core.

**Alcance da evidência.** O capítulo 17 §17.4 registra o que ainda deve ser medido.

---

## P10.4 — O que você otimizaria primeiro em escala?

**Resposta curta.**
1. Deduplicar tempestades de alertas (a maior alavanca).
2. Medir e aumentar a taxa de deflexão do rule engine.
3. Cache de prompt sobre o prefixo estável e versionado.
4. Rotear modelos elegíveis mais baratos para domínios de baixo risco, pela pontuação de custo do policy engine.
5. Uma política de retenção, para o armazenamento parar de crescer sem limite.

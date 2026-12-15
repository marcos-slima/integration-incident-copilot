# Nível 1 — Perguntas Executivas

## P1.1 — O que é o IIC?

**Resposta curta.** O IIC, Integration Incident Copilot, diagnostica incidentes de integração corporativa entre sistemas SAP e não-SAP. Ele lê o incidente, busca fatos no sistema de origem, pesquisa uma base de conhecimento curada e devolve a causa raiz provável, os próximos passos e a evidência por trás deles, com cada fonte marcada pelo quanto se pode confiar nela. Erros conhecidos são respondidos por regras determinísticas, sem custo de IA. O LLM trata só o que as regras não cobrem.

**Resposta aprofundada.**
- A entrada chega por cinco canais: UI web, REST, webhooks CloudEvents, AMQP 1.0 a partir do SAP Event Mesh/Solace, e outros agentes de IA via MCP e A2A.
- Dez conectores (CPI, ECC/S4 via RFC, PO/PI, CAP, SuccessFactors, APIM, Ariba, ServiceNow, Salesforce, Workday) trazem os fatos.
- Busca híbrida (densa + BM25) com um reranker multilíngue encontra o melhor playbook.
- Um rule engine responde os erros conhecidos. Sem regra aplicável e com evidência suficiente, um LLM explica; com evidência fraca, uma pessoa revisa **antes** de qualquer inferência paga.
- Toda resposta traz as fontes, os níveis de confiança e duas confianças, além da proveniência de modelo e prompt.

**Racional.** Em operação de integração, o *porquê* importa tanto quanto o *quê*. Uma resposta de IA sem explicação não é acionável; por isso a evidência faz parte do produto.

**Trade-offs.** O IIC recomenda, não executa. Remediação está fora do escopo de propósito até existirem ferramentas de escrita governadas.

**Alternativas / por que não.** Um chatbot sobre documentação não tem fatos do sistema nem modelo de confiança. Ferramentas de monitoramento (Cloud ALM, monitor do CPI) detectam *que* algo falhou, não *por que* nem *o que fazer*.

**Evidência.** `README.md`; cap. 01; UC-01…UC-09 em `docs/CASOS_DE_USO.md`, sustentados por `tests/test_casos_de_uso.py`.

**Próximas perguntas.** "Quem usa?" · "Qual a diferença para o Joule?" · "Está em produção?"

---

## P1.2 — Que problema ele resolve?

**Resposta curta.** Incidentes de integração atravessam fronteiras de responsabilidade, então ninguém é dono do diagnóstico. O analista pula entre monitor de mensagens, chamado, logs e conhecimento tácito, e os mesmos erros são diagnosticados de novo a cada vez. O IIC coloca os fatos e a correção conhecida na frente do analista numa resposta só, e diz quanto confiar nela.

**Resposta aprofundada.** Quatro dores:
1. Fatos espalhados entre sistemas → os conectores buscam automaticamente.
2. Erros recorrentes rediagnosticados → rule engine e playbooks curados.
3. Respostas de IA em que não se confia → evidência, teto de confiança, revisão humana com evidência fraca.
4. Dados de produção que não podem sair da empresa → política de soberania pela origem real, inferência local.

**Trade-offs.** O valor depende da qualidade do conhecimento curado. Base pequena significa mais escalonamentos para pessoas.

**Evidência.** cap. 03 §3.1; ADR-013.

**Próximas perguntas.** "Como você mede que funciona?" (P1.3, P11.11)

---

## P1.3 — Que valor de negócio ele gera?

**Resposta curta.** Menos tempo até o diagnóstico de erros de integração recorrentes, menos escalonamentos para os seniores, conhecimento retido, e adoção de IA sem orçamento obrigatório de SAP AI Core. Aqui eu sou cuidadoso: os mecanismos estão construídos e testados, mas ainda não houve piloto em produção, então a redução de MTTR **não foi medida**.

**Resposta aprofundada.**
- **Mensurável por construção:** o sistema já registra latência, deflexão pelo rule engine, taxa de escalonamento, acurácia verificada (`diagnosis_correct`) e custo real por diagnóstico.
- **Plano de piloto:** linha de base de MTTR e taxa de escalonamento por 4–6 semanas sem o IIC, depois comparar nas mesmas classes de incidente.
- **Ângulo econômico:** para ambientes sem BTP, a alternativa (AI Core + HANA Cloud obrigatório) fica na faixa de €130 mil a €270 mil no primeiro ano, segundo um agregador terceiro. O IIC roda em hardware local ou no contrato OpenAI/Azure que o cliente já tem.

**Trade-offs.** Sem piloto, afirmações de valor são hipóteses, e eu digo isso abertamente.

**Evidência.** cap. 02 §2.6 (KPIs e fontes de dados); material histórico removido, sem validação atual (ordem de grandeza, fonte única).

**Próximas perguntas.** "Com que KPI você se comprometeria?" → acurácia verificada ≥ 80 % e taxa de respostas fundamentadas ≥ 70 % como metas de piloto (cap. 14 §14.6).

---

## P1.4 — Por que essa solução precisa de IA?

**Resposta curta.** Ela precisa de IA para a cauda longa, não para tudo. Erros conhecidos são respondidos por código. A IA entra quando o incidente é texto livre com logs, o padrão não está nas regras e alguém precisa ligar sintomas, fatos do sistema e playbooks numa explicação. Isso é compreensão de linguagem, que regra nenhuma consegue enumerar.

**Resposta aprofundada.** O desenho é "determinístico primeiro, probabilístico por último". Roteamento, casamento de regras, evidência, teto de confiança, escalonamento e política de dados são código. O LLM escreve a explicação e pode decidir consultar uma fonte web aprovada. Mesmo assim, a saída dele é verificada: a fonte citada precisa ter sido recuperada, e a confiança é limitada pela evidência.

**Alternativas / por que não.** Só regras: cobre apenas o que já se conhece. IA em tudo: custo e comportamento imprevisíveis, difícil de auditar.

**Evidência.** cap. 09 §9.1 (mapa determinístico × probabilístico); ADR-001.

**Próximas perguntas.** "Por que não é só um workflow?" (P11.2) · "E se a IA errar?" (P5.6)

---

## P1.5 — Está em produção? Quem usa?

**Resposta curta.** Não, e eu sou preciso sobre o que está comprovado. Roda de ponta a ponta localmente e no CI. O pacote Kubernetes foi validado no k3d: rollout, probes, autenticação, diagnósticos por regra e por LLM, e escalonamento pelo HPA. Quatro conectores foram validados contra ambientes reais. O deploy no SAP BTP Kyma está pronto mas não foi aplicado, porque o acesso ao Kyma nunca foi liberado. Ainda não há usuários em produção.

**Evidência.** `docs/EVIDENCIA_K3D_2026-10-18.md`; cap. 01, "Current state"; cap. 11.

**Próximas perguntas.** "O que falta para um piloto?" → lista de curto prazo do roadmap (cap. 20 §20.2): Kyma com Postgres, avaliação do modelo cloud, alertas, backups, achados S1/S2.

---

## P1.6 — Como ele se relaciona com o SAP Joule e a estratégia de IA da SAP?

**Resposta curta.** É complementar. O Joule é o copiloto e orquestrador geral da SAP; o IIC é um especialista em incidentes de integração. Ele já expõe A2A e MCP, os protocolos que os ecossistemas de agentes usam, então um orquestrador no estilo do Joule pode delegar o diagnóstico de integração a ele. E ele roda onde a IA da SAP não está disponível, como ECC on-premise.

**Resposta aprofundada.** O Cloud ALM detecta; o IIC explica e recomenda. O Generative AI Hub poderia ser mais uma origem de LLM sob a mesma política de soberania. O Kyma é o runtime alvo. O registro no catálogo de agentes da SAP é um passo planejado (DA-31).

**Evidência.** cap. 07 §7.4; ADR-006; `packages/core/src/app/a2a/agent_card.py`.

**Próximas perguntas.** "Por que não construir sobre o AI Core?" (P2.3)

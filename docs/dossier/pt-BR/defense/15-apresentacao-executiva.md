# Apresentação Executiva — Roteiro de 10–15 Minutos

Doze slides, cerca de um minuto cada, mais três minutos para perguntas. Cada slide traz a **mensagem** (a frase que precisa ficar), o **conteúdo** e as **notas do apresentador**. Os diagramas reaproveitam as visões Mermaid do dossiê. Uma versão em slides (em inglês) foi publicada como deck; este roteiro serve para apresentar em português.

---

## 1. Problema (1 min)

**Mensagem:** incidentes de integração são os chamados mais caros, porque ninguém é dono do espaço entre os sistemas.

**Conteúdo:**
- Uma falha, três donos: emissor, middleware, receptor.
- Evidência espalhada: monitor de mensagens, chamado no ITSM, logs, wiki, a memória de um sênior.
- Os mesmos erros rediagnosticados: credenciais expiradas, IDoc 51, esgotamento de pool, mudança de contrato.

**Notas:** abra com um caso concreto. "Um pedido do Salesforce não chega ao S/4. Chamado no ServiceNow, log no CPI, timeout no OData. Quem olha primeiro, e onde?"

## 2. Oportunidade (1 min)

**Mensagem:** a IA pode encurtar o diagnóstico, mas só se for confiável, governada e acessível fora do SAP AI Core.

**Conteúdo:** a IA nativa SAP pressupõe BTP + AI Core + HANA Cloud. Chatbots genéricos não têm fatos do sistema nem controle de dados.

**Notas:** no Brasil, muitos clientes ainda estão em ECC on-premise ou sem orçamento de BTP para IA; é exatamente esse o público.

## 3. Solução (1 min)

**Mensagem:** o IIC devolve causa raiz, próximos passos e a evidência por trás deles, dizendo quanto confiar em cada fonte.

**Conteúdo:** cinco canais de entrada (UI, REST, eventos, MCP, A2A) → fatos + conhecimento + regras + IA limitada → resposta com fontes, níveis de confiança e duas confianças.

**Notas:** mostre o print do IDoc 51 do README: respondido por uma regra, zero chamadas ao LLM.

## 4. Arquitetura (1,5 min)

**Mensagem:** um pipeline determinístico com a IA confinada a um único passo.

**Conteúdo:** diagrama do cap. 01: supervisor → conector → RAG híbrido → regras → (checagem de evidência) → LLM via gateway → guardrails → relatório. Uma imagem, pronta para o Kyma.

**Notas:** "Tudo o que precisa ser idêntico a cada repetição é código. O LLM escreve a explicação."

## 5. Arquitetura de IA (1,5 min)

**Mensagem:** evidência em vez de autoavaliação.

**Conteúdo:**
- Regras primeiro (28).
- Evidência fraca → pessoa **antes** de qualquer chamada ao LLM.
- RAG híbrido + reranker multilíngue; contexto top-1.
- Confiança limitada pela evidência; fontes inventadas descartadas.
- Modelo escolhido no pipeline real (17/17); falha reproduzível num caso crítico desclassifica o modelo.

**Notas:** conte a história do qwen3.6 em duas frases: rejeitado uma vez, adotado depois que o pipeline evoluiu. O mesmo método nas duas vezes.

## 6. Arquitetura de integração (1 min)

**Mensagem:** multi-fornecedor por desenho, nativo SAP onde importa.

**Conteúdo:** 10 conectores (CPI, RFC, PO, CAP, SFSF, APIM, Ariba, ServiceNow, Salesforce, Workday); CloudEvents + AMQP 1.0 para o SAP Event Mesh; consumidores idempotentes; detecção de drift de contrato OData; A2A + MCP para agentes no estilo do Joule.

## 7. Segurança (1 min)

**Mensagem:** confidencial por padrão; o dado só vai para onde a política permite, decidido pelo endpoint real.

**Conteúdo:** soberania pela origem real, fail-closed; redação de dados pessoais antes de prompts e traces; criptografia em repouso; ferramentas somente leitura; credencial por superfície.

**Notas:** mostre o `GET /llm/policy`: "a política é auditável por uma API". Para público brasileiro, ligue isso à LGPD: dado pessoal não vai para prompt nem para trace.

## 8. DevOps (1 min)

**Mensagem:** a qualidade é imposta por máquinas.

**Conteúdo:** cerca de 1,94 mil testes, 84 % de cobertura; 24 quality gates que transformam afirmações da documentação e das medições em falhas de build; Qdrant, Neo4j e Postgres reais no CI; pacote Kubernetes validado no k3d.

## 9. Valor de negócio (1 min)

**Mensagem:** diagnóstico mais rápido de erros recorrentes, adoção governada de IA, conhecimento retido, mensurável desde o primeiro dia.

**Conteúdo:** KPIs já instrumentados: latência, deflexão, taxa de respostas fundamentadas, acurácia verificada, custo por incidente. Plano de piloto: 4–6 semanas de linha de base, depois comparação.

**Notas:** seja explícito: "Os mecanismos estão comprovados; o valor de negócio precisa de um piloto. É assim que mediríamos."

## 10. Decisões de arquitetura (1 min)

**Mensagem:** toda escolha importante é uma decisão registrada e revisitável.

**Conteúdo:** ~90 DAs → 21 ADRs; três exemplos:
- Threshold movido para depois do reranker.
- Soberania passou do rótulo do provider para a origem real.
- Revisão humana movida para antes da chamada ao LLM.

## 11. Limitações (1 min)

**Mensagem:** isto é o que ainda não está comprovado, e o plano.

**Conteúdo:** ainda não roda no Kyma; modelo de produção não avaliado; sem backups nem alertas; 6 de 10 conectores sem validação em ambiente real; segredos no histórico purgeados em 2026-10-21 (refs de PR residuais aceites); sem teste de carga.

**Notas:** dizer isso você mesmo é o momento de credibilidade da apresentação.

## 12. Evolução (1 min)

**Mensagem:** de copiloto de diagnóstico a plataforma de agentes para operação de integração, governada em cada passo.

**Conteúdo:** Curto prazo: Kyma, avaliação, prontidão operacional. Médio prazo: deduplicação de incidentes, escalonamento calibrado, memória de causas verificadas, Cloud ALM como fonte, registro no Joule/Agent Hub. Alvo: remediação governada com aprovação, sinais preditivos.

---

## Frase de encerramento

> "O IIC não pede que você confie na IA. Ele mostra a evidência, diz quanto confiar nela, e chama uma pessoa quando a evidência não basta."

## Perguntas prováveis no momento de Q&A

P1.3 (valor) · P2.2 (por que essa arquitetura) · P5.4 (alucinação) · P7.1 (proteção de dados) · P11.6 (escala) · P11.8 (o que você mudaria).

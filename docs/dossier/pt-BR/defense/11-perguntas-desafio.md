# Nível 10 — Desafio Arquitetural (Perguntas de Pressão)

Como lidar com pressão: **reconheça → reenquadre nos critérios → mostre a evidência → conceda o que for justo → diga o gatilho de revisão.** Nunca fique na defensiva. Uma concessão justa com um critério de revisão vale mais do que ganhar a discussão.

---

## P11.1 — "Não concordo com a sua escolha de banco de dados. Me convença."

**Resposta curta.** "Questionamento justo. Qual deles: o Postgres dos registros ou o Qdrant dos vetores? Para os registros, os critérios eram ACID para o registro de modelos e o ledger de orçamento, garantia append-only imposta pelo banco para o histórico de contratos, SQL para o Grafana, e ser opcional. O Postgres atende os quatro, e o CI prova as migrations e as 45 consultas dos dashboards. Para os vetores, eu precisava de BM25 e busca densa fundidos numa só consulta, porque códigos de erro são tokens exatos. O Qdrant faz isso nativamente; o pgvector precisaria de uma estratégia léxica separada."

**Concessão.** "Se consolidar bancos fosse a prioridade, pgvector com `tsvector` é uma escolha razoável. Eu mediria o Hit@1 no mesmo conjunto de avaliação antes de trocar."

**Evidência.** ADR-004, ADR-009; CI `migrations_and_dashboards`; CI `rag-quality`.

**Próximas perguntas.** "Por que não HANA Cloud?" → é uma dependência de licença que o produto foi desenhado para evitar; possível atrás da interface `retrieve()` para clientes que já têm HANA.

---

## P11.2 — "Por que isso não é só um workflow?"

**Resposta curta.** "Na maior parte, *é* um workflow, de propósito. O fluxo de controle é uma máquina de estados fixa, gerada e testada. O único passo que não é workflow é explicar incidentes que nenhuma regra cobre, e isso exige compreensão de linguagem. Tire o LLM e você tem um rule engine que responde erros conhecidos e diz 'desconhecido' para todo o resto."

**Racional.** Um workflow que também explica incidentes novos com evidência e confiança limitada é o produto. Um workflow que não explica é a situação de hoje.

**Evidência.** cap. 09 §9.1; ADR-001.

---

## P11.3 — "Por que você precisa de um agente?"

**Resposta curta.** "Preciso de pouquíssima autonomia, e limito a isso. O roteamento não é agêntico (o código decide). Os conectores não são ferramentas que o LLM chama (o código chama). A única decisão agêntica é consultar ou não uma fonte web aprovada, limitada a 8 passos. Sem fonte aprovada, o especialista é uma única chamada estruturada ao LLM. 'Agente' aqui descreve mais a interface (MCP/A2A para outros agentes) do que autonomia."

**Concessão.** "Se a avaliação mostrasse que a ferramenta web não acrescenta nada, eu a removeria e tiraria o ReAct de vez."

**Evidência.** ADR-010, ADR-011.

---

## P11.4 — "Por que não construir isso sem IA?"

**Resposta curta.** "Eu construí primeiro a parte sem IA: 28 regras, conectores, drift de contrato, evidência. Ela resolve o conhecido. A IA está lá para incidentes em texto livre que não batem com nenhuma regra, e mesmo assim cercada: evidência fraca vai para uma pessoa antes de qualquer chamada ao LLM, e toda resposta é limitada pelo que o pipeline observou. Se um cliente quiser só regras, o rule engine com HITL funciona com o LLM desligado."

---

## P11.5 — "Sua arquitetura é complexa demais. O que você removeria?"

**Resposta curta.** "Concordo: há superfície opcional que eu podaria ou manteria desligada até provar valor:
1. O caminho de enriquecimento por ontologia (fases 4–6 da DA-61), hoje desconectado.
2. O validador NER (DA-80): ligar ou apagar.
3. As tabelas de rollback (DA-82), esquema sem mecanismo.
4. As tabelas de A/B até existir um experimento.
5. O GraphRAG continua opcional até existir dado verificado.

O núcleo eu **não** removeria: supervisor, conectores, RAG híbrido, regras, escalonamento, gateway, guardrails. Cada um corrige um problema medido."

**Racional.** Complexidade é aceitável quando cada peça se justifica por um defeito ou requisito registrado. Funcionalidade desconectada não se justifica.

**Evidência.** cap. 18, TD-10…TD-13; auditoria R5.

---

## P11.6 — "Sua arquitetura não escala. Prove que estou errado."

**Resposta curta.** "Em parte você tem razão: hoje ela escala até umas 10× com configuração, e não além disso sem mudar o desenho; e eu ainda não rodei um teste de carga. O que está provado: API sem estado, estado compartilhado no Redis, escala pelo HPA no k3d, nivelamento por fila nas rajadas. O que quebra primeiro: capacidade de inferência, depois o worker único. Acima de 100× o problema é ruído, então a resposta é deduplicar incidentes antes de diagnosticar, não mais GPU. Meu próximo passo é um teste de carga registrado no k3d, com perfis só-regras e misto com LLM."

**Evidência.** cap. 15; ADR-019; 📏 HPA de 1 para 2 no k3d.

**Próximas perguntas.** "Números?" → ~11 diagnósticos com LLM por minuto a cada 4 vagas, a ~22 s (derivado do tempo do promptfoo); o caminho por regras é limitado pelo rate limiter, não pela CPU.

---

## P11.7 — "Qual é a decisão arquitetural mais fraca?"

**Resposta curta.** "Duas candidatas. Primeira, **segredos e gestão de chaves**: a chave mestra vem de uma variável de ambiente, uma tabela de configuração tem uma coluna que poderia guardá-la, e os valores com cara de segredo foram purgados do histórico em 2026-10-21, com risco residual aceite para refs de PR geridas pelo GitHub. É a que eu corrigiria primeiro. Segunda, os **thresholds de escalonamento** (0,45 / 0,62) são hipóteses explícitas, não valores calibrados. O desenho está certo, um sinal determinístico a partir de fatos observáveis, mas os números precisam de dados."

**Evidência.** cap. 10, S1/S2; TD-07.

---

## P11.8 — "O que você mudaria hoje?"

**Resposta curta.** "Cinco coisas:
1. Desenhar em torno de **impressão digital e deduplicação de incidentes** desde o primeiro dia.
2. Fazer do **gate de suficiência de evidência** a primeira decisão de desenho, não uma posterior.
3. Dividir o `nodes.py` e impor as camadas com contrato de imports e verificador de tipos desde a primeira semana.
4. Chamadas assíncronas ao LLM com cancelamento real.
5. KMS externo e OpenTelemetry desde o início.

O que eu manteria: determinístico primeiro, evidência em vez de autoavaliação, soberania pela origem real, gateway único, documentação testada."

**Evidência.** cap. 18 §18.3.

---

## P11.9 — "O que acontece se o número de incidentes aumentar 1.000×?"

**Resposta curta.** "Com 1.000× você não está diagnosticando incidentes, está se afogando em eventos. A arquitetura sobe um nível: uma camada de correlação sobre o broker de eventos agrupa eventos por impressão digital e janela de tempo, e o IIC diagnostica cada problema **distinto** uma vez e distribui a resposta. Tópicos particionados por sistema/tenant, uma camada de inferência dedicada e cotas por tenant. O contrato de eventos atual (CloudEvents, idempotência, AMQP) é o ponto de entrada certo para isso; a camada de correlação é a peça que falta."

---

## P11.10 — "O que acontece se o LLM começar a alucinar?" (por exemplo, depois de uma atualização de modelo)

**Resposta curta.** "Três linhas de defesa:
1. **Na mudança:** trocar modelo ou prompt dispara o promptfoo sobre o pipeline real, incluindo armadilhas de alucinação (identificadores desconhecidos, casos de causa errada), e o gate de digest bloqueia mudanças de prompt não testadas.
2. **Em execução:** fonte inventada é descartada e a confiança limitada, evidência fraca vai para uma pessoa, e a confiança segue a evidência, não o modelo.
3. **Depois:** o ciclo de verificação registra `diagnosis_correct`; acurácia verificada caindo ou taxa de abstenção subindo é o sinal de alerta. Eu faria rollback do modelo por configuração, já que é um valor do registro ou do ConfigMap."

**Autocrítica.** O alerta online de queda de acurácia ainda não existe; os dados para ele existem.

---

## P11.11 — "Como você prova que o Copilot realmente gera valor?"

**Resposta curta.** "Hoje eu consigo provar os **mecanismos** (testes, avaliações, execução no k3d), não o valor de negócio, porque não houve piloto em produção. A prova de valor está embutida no desenho: todo incidente registra latência, deflexão, escalonamento, custo e, depois da verificação, se estava correto. Um piloto mediria a linha de base de MTTR e escalonamento por 4–6 semanas sem o IIC, e depois as mesmas classes de incidente com ele. Critérios de sucesso: acurácia verificada ≥ 80 %, taxa de respostas fundamentadas ≥ 70 %, redução de MTTR nas classes recorrentes, custo por incidente dentro do orçamento."

**Evidência.** cap. 02 §2.6; cap. 14 §14.6.

---

## P11.12 — "17 casos de teste não é pouco para escolher um modelo?"

**Resposta curta.** "Sim, para uma afirmação estatística. É uma suíte de regressão com os casos que mais importam, incluindo armadilhas de guardrail, e a regra de decisão é sobre falha reproduzível em casos críticos, não sobre médias. Na recuperação eu aplico estatística (McNemar em 90 consultas), e ela mostrou que o benchmark saturou. O próximo passo é um conjunto de avaliação maior e mais difícil, de preferência montado a partir de incidentes verificados num piloto."

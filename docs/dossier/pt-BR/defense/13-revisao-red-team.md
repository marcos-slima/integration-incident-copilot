# Revisão Red Team da Arquitetura

> **Nota de revisão.** Avaliação histórica da revisão indicada no texto. Consulte a [revisão atual](../../REVISAO.md) para as evidências e pendências verificadas.

**Papéis assumidos:** arquiteto principal, CTO, arquiteto de segurança e arquiteto de IA, cada um procurando problemas.

**Linha de base:** `cde10c9` (2026-10-21). Correções não commitadas no working tree no momento da escrita aparecem como **(correção em andamento)**.

**Formato:** Achado → Severidade → Por que importa → Evidência → Recomendação → Pergunta esperada na entrevista.

Severidade: **Crítica** (impede qualquer uso em produção) · **Alta** (corrigir antes de um piloto) · **Média** (corrigir durante o piloto) · **Baixa** (backlog).

## Resumo

| Severidade | Qtde | IDs |
|---|---|---|
| Crítica | 0 | — |
| Alta | 5 | RT-01 … RT-05 |
| Média | 10 | RT-06 … RT-15 |
| Baixa | 7 | RT-16 … RT-22 |

## Alta

### RT-01 — Valores com cara de segredo no histórico público do git; o CI varre só a árvore atual
- **Por que importa:** um repositório público com credenciais recuperáveis é exposição imediata, e encerraria uma revisão de segurança.
- **Evidência:** auditoria IIC-AUD-204; histórico purgado em 2026-10-21, branches/tags limpas, CI agora varre árvore + histórico completo. Refs ocultas `refs/pull/4..8/head` aceites pelo mantenedor em 2026-10-21.
- **Recomendação:** rotacionar todas as credenciais afetadas; pedir ao GitHub Support para remover as `refs/pull/*` residuais; ativar o push protection. Feito: purge do histórico e scan de histórico completo no CI (2026-10-21).
- **Pergunta esperada:** P7.3, "Como os segredos são gerenciados?"

### RT-02 — Desenho da chave mestra de criptografia
- **Por que importa:** o Fernet protege credenciais e evidência, mas a chave mestra vem de uma variável de ambiente, e `llm_runtime_config` tem uma coluna `llm_credentials_master_key`. Se um dia for preenchida, chave e texto cifrado ficam no mesmo banco.
- **Evidência:** `packages/core/src/app/admin/models.py` (colunas de `llm_runtime_config`); cap. 10 §10.4.
- **Recomendação:** remover a coluna (migration) ou forçar NULL com check constraint; buscar a chave em KMS ou cofre de segredos (BTP Credential Store, Vault, KMS de nuvem) com envelope encryption; documentar a rotação da chave.
- **Pergunta esperada:** P6.6, P11.7.

### RT-03 — Modelo de produção não avaliado
- **Por que importa:** toda a qualidade medida se refere ao modelo local. O Kyma usa `gpt-4o-mini`, e com a política confidencial por padrão a maior parte do tráfego vai, na prática, para o Azure OpenAI. A qualidade na produção pretendida é desconhecida.
- **Evidência:** gate `deployed_model_evaluated` em WARN; `deploy/kyma/configmap.yaml`.
- **Recomendação:** rodar a suíte promptfoo contra o deployment Azure que de fato atende; transformar o gate em FAIL para tags de produção.
- **Pergunta esperada:** P5.1.

### RT-04 — Sem backups, retenção nem DR
- **Por que importa:** os registros operacionais (incidentes, verificações, consumo) são a trilha de auditoria e os futuros dados de calibração e treino. Perdê-los é perder o ciclo de aprendizado do produto.
- **Evidência:** cap. 08 §8.6; cap. 16 §16.5.
- **Recomendação:** Postgres gerenciado com PITR; job de retenção; ensaio de restauração de DR; snapshot do Qdrant para a camada de referência.
- **Pergunta esperada:** P9.8.

### RT-05 — Sem alertas; sem teste de carga registrado
- **Por que importa:** sem alertas, uma degradação em produção é descoberta pelos usuários. Sem teste de carga, as afirmações de capacidade são derivadas, não medidas.
- **Evidência:** cap. 14 §14.7; cap. 15 (nota de honestidade).
- **Recomendação:** conjunto de PrometheusRule (readiness, pico de fallback, circuito aberto, orçamento excedido, consumo de SLO, fila acumulada); testes de carga e de pico registrados no k3d.
- **Pergunta esperada:** P11.6.

## Média

| ID | Achado | Por que importa | Evidência | Recomendação | Pergunta |
|---|---|---|---|---|---|
| RT-06 | **Funcionalidades mortas ou desconectadas**: validador NER (DA-80), nó de ontologia (correção em andamento, agora desconectado), tabelas de rollback (DA-82), "rollback" da DA-86 sem efeito no RAG | Excesso de engenharia; falsa sensação de capacidade; revisores percebem rápido | IIC-AUD-205/206/304 | Definição de pronto = "no caminho real + validado"; ligar ou apagar | P11.5 |
| RT-07 | `tenant_id` aceito pela API e ignorado pelo pipeline | O contrato promete um isolamento que não existe | IIC-AUD-208 | Tirar do modelo público ou implementar isolamento por linha | P7.2 |
| RT-08 | Sem papéis, sem federação com IdP; APIRule `noop` | Expectativa corporativa de controle de acesso | cap. 10 §10.3 | OIDC + papéis; APIRule v2 com JWT | P7.2, P7.5 |
| RT-09 | Thresholds de escalonamento e de referência não calibrados; o de referência depende do `nomic-embed-text`, mas o Kyma usa fastembed | A precisão do HITL e o comportamento do fallback diferem do que foi medido | TD-07, TD-08 | Calibrar com incidentes verificados; medir de novo por backend de embedding | P11.7 |
| RT-10 | Benchmark de recuperação saturado (15 documentos, n=90 sem diferença significativa) | Não dá para validar futuras mudanças de recuperação ou de modelo | `docs/RERANKER_BENCHMARK.md` | Conjunto de avaliação mais difícil; ampliar a base curada | P11.12 |
| RT-11 | Worker único; host local de inferência é SPOF | Limites de vazão e de disponibilidade | cap. 16 §16.4 | KEDA pela profundidade da fila; segundo nó de inferência ou endpoint gerenciado | P9.1 |
| RT-12 | Higiene de dependências: CVEs conhecidos (IIC-AUD-203), pisos frouxos (`mcp>=1.9.0`, IIC-AUD-307) | Exposição da cadeia de suprimentos; instalações novas podem quebrar | Auditorias R4/R5 | **Corrigido:** `mcp>=2.0,<3`; `certifi 2026.10.19`; `pillow 13.0.0` via override. `pip-audit`/`bandit` verdes | P8.1 |
| RT-13 | O watchdog não consegue cancelar uma chamada ao LLM travada | Uma chamada presa ocupa uma vaga do bulkhead | TD-05 | Gateway assíncrono com clientes canceláveis | P9.4 |
| RT-14 | Divergência na prosa da documentação: tabela STRIDE do `docs/SECURITY.md`, documento de TCO, métricas de teste do README, traduções EN | Revisores conferem prosa com código; uma afirmação errada contamina o resto | IIC-AUD-207/211/214; nota no cap. 10 | Corrigir os docs; estender os gates às tabelas de afirmações conhecidas | P8.3 |
| RT-15 | Sem contexto de trace W3C; logs em texto sem correlation id | Incidentes de integração atravessam sistemas; os traces param no IIC | cap. 14 §14.1/§14.3 | Instrumentação OTel; logs JSON com `incident_id`/`trace_id` | P4.4 |

## Baixa

| ID | Achado | Recomendação |
|---|---|---|
| RT-16 | Tags fora de ordem (`v2.0.x` antes da `v1.4.0`) | Apagar ou anotar as tags avulsas |
| RT-17 | Sem push de imagem, SBOM ou assinatura; CD manual | GHCR + syft + cosign nas tags |
| RT-18 | Sem DAST nem varredura de imagem; `readOnlyRootFilesystem: false`; sem `NetworkPolicy` | ZAP baseline, Trivy, endurecer os manifests |
| RT-19 | Worker no Kyma: senha do Redis na linha de comando, sem probes (IIC-AUD-314) | Variável de ambiente/arquivo de segredo; liveness probe |
| RT-20 | Hermeticidade do gate depende do `.git` (IIC-AUD-309); teste AMQP falha sem proton com SSL (IIC-AUD-310) | Correção em andamento (teste AMQP); gate que respeite o parâmetro `root` |
| RT-21 | mypy cobre 9 módulos; sem contrato de camadas de import (IIC-AUD-316) | Expandir mypy + import-linter no CI |
| RT-22 | Preço padrão fixo (USD 0,01 por mil tokens) para modelos cloud sem preço no registro | Carregar preços reais; avisar quando o padrão for usado |

## Veredito: excesso ou falta de engenharia

| Área | Veredito | Motivo |
|---|---|---|
| Governança de IA (gateway, política, soberania, orçamento, taxonomia de falhas) | Na medida certa para as restrições declaradas | Cada peça fecha uma lacuna registrada |
| Quality gates (23) | Um pouco pesado, mas justificado | Mantenedor único + agentes de IA; cada gate corrige um desvio que aconteceu |
| Ontologia / SKOS / Neo4j | Excesso para os dados atuais | Ainda não há dado verificado para explorar; manter opcional ou remover |
| Cinco superfícies de API | Justificado | Adaptadores finos, um pipeline |
| Operação (alertas, backups, DR, CD) | Falta engenharia | Feito para desenvolvimento; precisa de um sprint de prontidão para piloto |
| Identidade e multi-tenancy | Falta para uso corporativo | Suficiente para um piloto com um cliente e poucos usuários |

## Decisões ainda sem evidência suficiente

| Decisão | Evidência que falta |
|---|---|
| A persona SAP supera a genérica em casos SAP | Nenhuma avaliação comparativa (limitação 3 da DA-22) |
| Thresholds de escalonamento 0,45 / 0,62 | Nenhum dataset de calibração |
| Valor de negócio (MTTR) | Nenhum piloto |
| Capacidade em 10× | Nenhum teste de carga |
| Prontidão para o Kyma | Nenhuma execução em cluster real |

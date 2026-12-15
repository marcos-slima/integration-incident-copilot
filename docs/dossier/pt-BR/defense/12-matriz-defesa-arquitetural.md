# Matriz de Defesa Arquitetural

A folha de revisão em uma página: cada linha é uma decisão que você precisa defender em menos de um minuto.

| Decisão | Por quê | Alternativa | Trade-off | Risco | Evidência | Pergunta |
|---|---|---|---|---|---|---|
| Monólito modular, pipeline LangGraph determinístico | Auditabilidade, reprodutibilidade, um mantenedor | Microsserviços; agente autônomo | Sem escala por etapa; menos autonomia | Módulos grandes (TD-01) | ADR-001; `packages/core/src/app/agent/graph.py::build_graph` | P2.1, P2.2, P11.2 |
| LLM só depois das regras e da checagem de evidência | Custo, confiança, latência | LLM para tudo | Alguns casos vão para pessoas | Thresholds não calibrados | ADR-010; UC-01; `tests/test_hitl.py` | P1.4, P11.4 |
| Supervisor roteia em código | Reproduzível, gratuito | Roteador por LLM | Limites de palavra-chave/tipo de interface | Valor das personas não medido | DA-22; `packages/core/src/app/agent/supervisor.py::classify_domain` | P5.10, P11.3 |
| Evidência em vez de autoavaliação | Confiança do LLM não é confiável | Confiar no que o modelo declara | Respostas certas às vezes ficam com teto | Tetos heurísticos | invariante 4; `tests/test_evidence.py` | P2.6, P5.4 |
| Verificação da fonte citada | Detecta fontes inventadas | Instrução no prompt | Exige atribuição top-1 | Erros dentro do documento ainda possíveis | `tests/test_casos_de_uso.py::test_uc02_fonte_inventada_pelo_llm_e_descartada` | P5.4 |
| RAG híbrido + cross-encoder, admissão após o rerank | Códigos exatos + paráfrases; correção de defeito real | Só denso; threshold antes do rerank | ~1,5 GiB por pod | Benchmark saturado | ADR-008; DA-25/42 | P5.2, P6.3 |
| Contexto top-1 | Evita mistura; citação verificável | Contexto top-k | Sem raciocínio sobre vários documentos | Perde incidentes com várias causas | DA-1 | P2.4 |
| RAG, não fine-tuning | Atualização, citações, sem dataset | Fine-tuning | Tamanho do prompt / dependência da recuperação | Cobertura do corpus | cap. 09 §9.5 | P5.3 |
| Modelo local de pesos abertos, escolhido no pipeline real | Soberania, custo, independência de fornecedor | Só fronteira em nuvem; só AI Core | Menos capacidade bruta | Modelo do Kyma não avaliado | ADR-007; promptfoo 17/17 | P5.1, P11.12 |
| Soberania pela origem real, fail-closed | Rótulos mentem; modo desconhecido falhava aberto | Roteamento por rótulo | Requisições falham em vez de degradar | Redação só por regex no `cloud_with_dlp` | ADR-013; DA-43; `GET /llm/policy` | P7.1 |
| AI Gateway único + policy engine | Ponto único de governança | Chamadas diretas dos nós | Uma abstração a mais | — | invariante 3; `packages/core/src/app/llm/routing.py::evaluate_routing` | P3.3 |
| Ferramentas somente leitura, registro fail-closed | Injeção não vira ação | Conjunto amplo de ferramentas | Sem remediação | — | ADR-011; `packages/core/src/app/mcp/policy.py::enforce` | P5.7, P7.4 |
| Credencial por superfície + sessão para pessoas | Raio de impacto; usabilidade | Uma chave compartilhada | Vários segredos | Sem papéis / IdP | ADR-014; DA-54 | P7.2 |
| CloudEvents + AMQP 1.0 + RQ + idempotência | Brokers SAP nativos; at-least-once | Só webhook; aiormq; Kafka | Proton síncrono em app assíncrona | Sem execução com broker real | ADR-005; DA-40 | P4.3, P4.5 |
| Cinco superfícies, um pipeline | Alcance nos ecossistemas de agentes | Só REST | Mais superfícies a proteger | Instabilidade dos protocolos | ADR-006 | P1.6 |
| Postgres opcional, gravação best-effort | Clone e rode; disponibilidade | Banco obrigatório | Sem auditoria nos perfis sem banco | Crescimento sem limite | ADR-004 | P6.1, P9.3 |
| Qdrant | Esparso + denso nativos | pgvector | Um serviço a mais | Instância única | ADR-009 | P6.2, P11.1 |
| Pods sem estado + estado compartilhado no Redis + bulkhead | Corretude entre réplicas; latência previsível | Sessão fixa; concorrência ilimitada | Redis obrigatório com mais de 1 réplica | Sem teste de carga | ADR-019 | P9.5, P11.6 |
| Degradação para disponibilidade, falhas tipadas | Indisponibilidade degrada, bug aparece | Fallback para qualquer erro | Erros explícitos | Sem testes de caos | ADR-020; DA-68 | P5.8, P9.4 |
| Uma imagem, Kustomize, validação no k3d | Paridade, reprodutibilidade | Helm; cópias por ambiente | Kyma não comprovado | Depreciação do APIRule | ADR-017; `docs/EVIDENCIA_K3D_2026-10-18.md` | P2.5, P8.2 |
| Quality gates como testes | Afirmações viram invariantes | Revisão manual | Manutenção dos gates | Problemas de hermeticidade | ADR-016; 24 gates | P8.1, P8.3 |
| Grafo real + bordas substituídas | Pega bugs de integração de forma determinística | Mock de cada nó | Qualidade do LLM avaliada à parte | Sem testes de carga/caos | ADR-018 | P8.1 |
| Evitar → orçar → medir → rotear dentro da política | Custo limitado e medido | Só teto por chamada | Manter preços no registro | Preço padrão fixo | ADR-021 | P10.1, P10.2 |
| Observabilidade em três planos | Ciente de IA, soberana | APM genérico | Três ferramentas | Sem alertas, sem OTel | ADR-015 | P4.4 |

# Revisão técnica do dossiê do IIC

## Baseline e alcance

A revisão usou a branch local `feat/dfe-runtime-existing-kb`, commit
`e57e42f8c654d25b28ae18cd4aa9a8a1672dc42b`, e as alterações da árvore de
trabalho pertinentes à propriedade dos componentes, às dependências e à CI.
O inventário de entrada contém 107 arquivos. O Git rastreava apenas o capítulo
05 nesta baseline. A árvore revisada e o patch foram preparados sobre os
arquivos locais existentes, incluindo os ainda não rastreados.

| Coleção | Conteúdo de entrada |
|---|---|
| Dossiê principal | Índice e 21 capítulos em inglês |
| Decisões | Catálogo e 21 ADRs em inglês |
| Defesa arquitetural | 16 documentos em inglês e 16 equivalentes em português |
| Apresentações | Guia, dois manifests e 14 slides por idioma |

As avaliações red team, a maturidade e as medições antigas conservam o sentido
histórico das respectivas baselines. Evidência quantitativa local desta revisão
aparece abaixo. Documentos em inglês e português são pareados quando têm o
mesmo escopo. O dossiê principal e os ADRs existentes são em inglês.

## Correções verificadas

| Tema | Alteração | Evidência |
|---|---|---|
| Propriedade e runtime | IIC possui o shell e a entrega. Copilot Platform possui o core, UI e operações compartilhados. O checkout ainda consome snapshots por workspaces. | [Matriz de propriedade](../REPOSITORY_OWNERSHIP.md) · [Entrada ASGI](../../iic_copilot/main.py) · [Fronteiras](../../architecture/boundaries.toml) |
| Grafo e revisão humana | `ontology_enrich` executa antes de `report`. `domain_tools` é condicional antes da busca. A pendência antes da inferência pode existir sem retomada. | [Grafo](../../packages/core/src/app/agent/graph.py) · [Nós](../../packages/core/src/app/agent/nodes.py) · [Teste HITL](../../tests/test_hitl.py) |
| RAG | A admissão usa o score do reranker quando disponível, com cosseno denso de fallback. O score serve à seleção, e a avaliação de acerto precisa de outra medida. | [Retriever](../../packages/core/src/app/rag/retriever.py) · [Benchmark](../RERANKER_BENCHMARK.md) |
| API e dados | Contratos distintos para diagnóstico, tasks, jobs e confirmação. REST e MCP compartilham chave. DA-86 troca a versão ativa no SQL, e restauração vetorial requer validação própria. | [API](../../packages/core/src/app/main.py) · [MCP](../../packages/core/src/app/mcp/server.py) · [Admin](../../packages/core/src/app/admin/routes.py) |
| Operação e infraestrutura | Buckets SlowAPI por processo, métricas opcionais com token e diferenças entre k3d e Kyma. O manifesto do worker Kyma passa `REDIS_URL` ao RQ por argumento e não declara liveness. | [Rate limiter](../../packages/core/src/app/rate_limit.py) · [Métricas](../../packages/core/src/app/metrics.py) · [Worker](../../deploy/kyma/worker.yaml) · [Evidência k3d](../EVIDENCIA_K3D_2026-10-18.md) |
| CI e apresentação | 24 gates registrados, fronteiras de importação e workflow reutilizável `shared-artifacts`. Estatísticas R5 rotuladas como históricas. Imagem da apresentação disponível localmente. | [Gates](../../packages/core/src/app/evaluation/gates.py) · [Workflows por produto](../CI_PRODUTOS.md) · [Imagem do IDoc](../assets/diagnostico-idoc51.png) |

## Lacunas e verificação

- **Ambiente real.** Confirmação por operação de conector, rota cloud no
  deployment alvo, broker CloudEvents/AMQP, Kyma gerenciado, restauração
  de índices e ciclo de retenção dependem de ensaios do ambiente.
- **Operação de IA.** A revalidação do modelo continua vinculada a provedor,
  prompt, embeddings e corpus. Capacidade, SLOs e ganho de MTTR exigem
  dados operacionais. A cobertura de autorização por tenant permanece parcial.
- **Testes da baseline.** Foram executados testes de diagramas, escalonamento,
  skills, fila, degradação da ontologia, overlay e política MCP na cópia de
  verificação. Resultado inicial de **88 aprovados e 1 falha**. O teste de
  sincronização da documentação de CI encontrou o job `shared-artifacts`
  no workflow local, ausente no diagrama de `docs/QUALITY_GATES.md`. O
  capítulo 12 deste dossiê foi alinhado. O arquivo externo ao dossiê
  permanece como pendência identificada. Um recorte adicional de HITL e
  admissão RAG concluiu com **16 aprovados** e dois testes HTTP não selecionados.
- **Portal HTML.** Verificação de 110 páginas alcançáveis pelo índice, 26
  diagramas SVG e 3.027 referências internas a páginas, âncoras e recursos.
  O Firefox abriu amostras a 420 e 1.260 pixels. A busca no índice, a troca
  de idioma e as notas de apresentação foram verificadas.
- **Autoridade das evidências.** A leitura da árvore e a execução local
  sustentam as afirmações acima. Os resultados remotos de CI e as regras de
  branches exigem verificação no ambiente remoto.

Abra o [índice HTML](html/index.html) para consultar a coleção completa,
com os diagramas estáticos, os índices por assunto e a navegação entre idiomas.

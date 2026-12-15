# Documentação — Integration Incident Copilot

Comece pela [matriz de responsabilidades](REPOSITORY_OWNERSHIP.md).
Ela distingue o produto IIC, a plataforma compartilhada e os snapshots desta
branch. Guias com baseline antiga devem ser lidos com esse contexto.
Quando um documento divergir do código, confira o código e o alcance da evidência.

## Pontos de entrada

| Objetivo | Documento |
|---|---|
| Rodar pela primeira vez | [Guia inicial](GETTING_STARTED.md) |
| Iniciar o ambiente no dia a dia | [Uso diário](USO_DIARIO.md) |
| Usar REST, UI, CLI, MCP, A2A e eventos | [Guia do usuário](USER_GUIDE.md) |
| Avaliar o produto | [Roteiro de avaliação](ROTEIRO_DE_AVALIACAO.md) |
| Aprender e depurar | [Manual](MANUAL.md); tutorial de debug em docs/learning/TUTORIAL_ARQUITETURA_DEBUG.md (material local, fora do versionamento) |
| Implantar: local, Compose, Kubernetes ou Kyma | [Implantação](DEPLOYMENT.md) |
| Resolver falhas | [Troubleshooting](TROUBLESHOOTING.md) |
| Adaptar o produto | [Customização](CUSTOMIZACAO.md) |

## Referência técnica

| Documento | Escopo |
|---|---|
| [Arquitetura](ARCHITECTURE.md) | Componentes, contratos, diagramas e limites de validação |
| [Decisões de arquitetura](DECISOES_DE_ARQUITETURA.md) | Registro das decisões e sua fundamentação |
| [Conectores](CONNECTORS.md) | Configuração, contratos e validação por conector |
| [Casos de uso](CASOS_DE_USO.md) | Cenários funcionais e técnicos |
| [Cobertura](COVERAGE_MAP.md) | Mapa gerado de produto × mecanismo; não editar à mão |
| [Quality gates](QUALITY_GATES.md) | Verificações automáticas e seus limites |
| [CI por produto](CI_PRODUTOS.md) | Pipelines e compatibilidade durante a transição |
| [Segurança](SECURITY.md) | Threat model, autenticação e limites dos controles |
| [Rate limiting](RATE_LIMITING.md) | Limites e armazenamento |
| [Governança](GOVERNANCA.md) | Processos, responsabilidades e manutenção |
| [Coleção GRC](governance/README.md) | Mapeamento, preparação de auditoria e checklist |
| [Glossário](GLOSSARY.md) | Siglas e termos do projeto |
| [Rastreabilidade](TRACEABILITY.md) | Baselines, evidências e divergências inspecionadas |

## Validações e material complementar

| Coleção | Conteúdo |
|---|---|
| [Kubernetes local](TUTORIAL_K3D_KUBERNETES_LOCAL.md) | Procedimento de reprodução; [evidência de 18/10/2026](EVIDENCIA_K3D_2026-10-18.md) |
| [Benchmarks](benchmarks/README.md) | [Reranker](RERANKER_BENCHMARK.md) e avaliação histórica de modelos para OpenCode |
| [Propostas](proposals/README.md) | Roteiros de evolução separados de contratos implementados |
| `learning/` | Aulas, trilha e tutorial Python/TypeScript locais, fora do versionamento |
| `exports/` | Exportações locais; o Markdown é a fonte de referência |
| `dossier/` | Dossiê, defesa e apresentações; material complementar em revisão |
| `interno/` | Notas de trabalho e propostas locais arquivadas, fora do versionamento |

## Traduções e manutenção

[English documentation](en/README.md). O português é a referência editorial;
as traduções preservam sua baseline e podem ficar atrás da fonte consolidada.
O guia inglês de Compose aponta para o procedimento português consolidado.

Acrescente documentos de referência neste índice ou no índice da coleção.
Preserve evidências e conteúdo exclusivo; arquive planos antigos com seu contexto.
Logs, backups e prévias temporárias ficam fora do acervo publicado.
Verificações automáticas não comprovam atualidade da prosa nem execução em tenant.

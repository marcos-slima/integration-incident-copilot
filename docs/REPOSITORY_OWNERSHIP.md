# Responsabilidades entre repositórios

Consolidação de 2026-11-17, baseada nos checkouts locais dos três projetos.
Este documento define o destino das mudanças e a transição desta branch de
preparação. Não comprova publicação de releases, execução remota de CI ou
migração de instalações existentes.

## Fontes canônicas

| Repositório | Responsabilidade | Construção, validação e entrega |
|---|---|---|
| [Copilot Platform](https://github.com/marcos-slima/copilot-platform) | Core Python, app.sdk, grafo, gateway, RAG, evidências, autenticação, conectores, core-ui e operações compartilhadas | CI da plataforma, testes/invariantes compartilhados, migrations, queries, distribuição e releases independentes de core, core-ui e operações |
| [IIC](https://github.com/marcos-slima/integration-incident-copilot) | Shell backend/UI de integração, contratos de consumidor, imagem e manifests do produto | CI e entrega do produto IIC; adoção explícita das versões compartilhadas |
| [FISC](https://github.com/marcos-slima/fiscal-incident-support-copilot) | Domínio fiscal, NF-e 55/leiaute 4.00, XML/XSD, UI fiscal, revisão humana e imagem do produto | CI, testes e entrega do produto FISC; adoção explícita das versões compartilhadas |

Mudanças na implementação compartilhada são feitas em Copilot Platform.
Os produtos importam Python por app.sdk e UI pelo índice de @copilot/core-ui
(e pelo subcaminho público de CSS). Atualizações de bibliotecas exigem revisão
das versões, URLs, hashes e locks do consumidor. Operações têm versão própria;
a combinação com o core deve ser validada, sem presumir igualdade de versões.
Cada deployment mantém seu banco e seu ciclo de migração.

## Situação deste checkout de preparação

Esta branch ainda contém packages/core e packages/core-ui,
migrations e testes do antigo monorepo. O workspace Python, o workspace npm
e o Dockerfile continuam usando esses caminhos. São snapshots necessários à
compatibilidade local, não fontes paralelas de evolução dos componentes.
A existência desses arquivos não transfere a responsabilidade de volta ao IIC.

O FISC local já declara dependências externas de Copilot Platform e registra
as versões e os hashes em seu manifesto shared-libraries.json. Isso não
comprova que este checkout do IIC já tenha feito o mesmo: seus manifests ainda
resolvem pacotes de workspace. A migração desses manifests requer uma mudança
própria, com validação do consumidor e da imagem.

## Pipelines durante a transição

| Pipeline neste checkout | Papel |
|---|---|
| tests.yml e quality.yml | Preservam a regressão e os gates existentes da branch até a retirada coordenada dos vínculos locais |
| ci-scope.yml | Seleção de escopos da topologia histórica; não define propriedade de componentes |
| (removido) dfe.yml | Snapshot fiscal histórico retirado deste checkout; entrega oficial pertence ao FISC |
| shared-distribution.yml | Reutilizável pela CI do IIC para build/verificação de compatibilidade; upload de snapshot somente manual; releases oficiais pertencem a Copilot Platform |

Os artefatos dos dois workflows históricos recebem nomes explícitos de snapshot.
Não devem ser promovidos a novas releases de bibliotecas ou do produto fiscal.
Releases históricas existentes no IIC mantêm seus identificadores e procedência.
Nenhum check obrigatório ou ruleset remoto foi alterado por esta consolidação.
Se exigirem checks dos workflows agora manuais, devem ser reconciliados na
integração da branch, usando os checks oficiais correspondentes.

## Retirada dos vínculos remanescentes

1. Migrar o consumidor IIC para versões externas explícitas e hashes/locks,
   alinhados à combinação aprovada na plataforma.
2. Validar contratos, UI, wheel e imagem do IIC usando os artefatos externos.
3. Retirar os membros históricos dos workspaces e os COPY correspondentes do
   Dockerfile em uma mudança coordenada; atualizar scripts, testes e gates que
   ainda dependem desses caminhos.
4. Arquivar os pipelines históricos quando não houver referências executáveis.
   A CI de cada produto e a matriz de consumidores da plataforma preservam a
   cobertura correspondente.

Os passos acima são pendências de transição; não foram executados por esta
consolidação. O seletor já inclui dashboards e documentação incorporada aos artefatos no
escopo compartilhado. A execução do bundle operacional nos consumidores
permanece nas próximas etapas do plano de auditoria.

## Referências atuais

- [Propriedade e testes da plataforma](https://github.com/marcos-slima/copilot-platform/blob/main/docs/OWNERSHIP.md)
- [Arquitetura da plataforma](https://github.com/marcos-slima/copilot-platform/blob/main/docs/PLATFORM.md)
- [Releases da plataforma](https://github.com/marcos-slima/copilot-platform/blob/main/docs/RELEASES.md)
- [Repositório fiscal](https://github.com/marcos-slima/fiscal-incident-support-copilot)

Decisões e tutoriais antigos mantêm o contexto do monorepo. Para escolher o
repositório de uma nova mudança, prevalece esta matriz e a documentação atual
do repositório responsável.

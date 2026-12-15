# CI por produto após a extração

A [matriz de responsabilidades](REPOSITORY_OWNERSHIP.md) define a propriedade
atual. Core, core-ui e operações são construídos e publicados em
[Copilot Platform](https://github.com/marcos-slima/copilot-platform).
A CI fiscal oficial está no
[FISC](https://github.com/marcos-slima/fiscal-incident-support-copilot).
O IIC mantém a validação e entrega do produto de integração.

## Compatibilidade desta branch

Este checkout ainda usa workspaces locais e preserva as verificações existentes
em tests.yml e quality.yml. O seletor ci-scope.yml usa o diff completo de push
ou o merge-base do PR, incluindo caminhos antigos e novos de arquivos movidos.
Arquivos desconhecidos e falhas de diff selecionam todos os escopos.
O quality gate determinístico permanece ativo.

O workflow dfe.yml continua exclusivamente manual. O workflow
shared-distribution.yml aceita chamada reutilizável pela CI do IIC para validar
os artefatos de compatibilidade; seu upload de snapshot ocorre apenas em
execução manual. Seus artefatos historical-fisc-snapshot e historical-shared-snapshot servem
para reproduzir a topologia anterior. Não constituem candidatos oficiais para
releases atuais. Para entregar o FISC ou uma biblioteca, use o repositório
responsável e sua política de publicação.

Os checks IIC CI status e Quality CI status agregam os jobs automáticos desta
branch. IIC CI status inclui a validação reutilizável shared-artifacts. O status
do workflow fiscal histórico aparece somente quando acionado manualmente. Esta mudança não altera rulesets remotos: conferir checks exigidos
na integração da branch, sem substituir cobertura por um workflow manual.

## Limites e próximos passos

A migração do IIC para dependências externas e a retirada dos snapshots devem
atualizar manifests, locks, Dockerfile, testes e gates em conjunto. Até lá,
as verificações locais compartilhadas protegem este snapshot; a CI da plataforma
é a responsável pela evolução das bibliotecas.

## Seleção de escopos

As entradas entregues nos pacotes são classificadas antes das exclusões de
documentação e antes do agrupamento genérico de deploy.

| Caminhos alterados | Resultado |
|---|---|
| deploy/grafana/dashboards/ | Escopo compartilhado: validação SQL, regressão IIC e build/verificação dos artefatos |
| packages/core/README.md, packages/core-ui/README.md, packages/core/docs/OPERATIONS.md | Escopo compartilhado: build/verificação dos arquivos entregues |
| Demais recursos do core, migrations, licenças, manifests, locks e scripts | Escopo compartilhado, inclusive caminhos desconhecidos |
| Demais arquivos em deploy/, shell IIC e docker-compose.yml | Escopo IIC |
| Documentação editorial em docs/ ou packages/core/docs/, READMEs da raiz | Jobs pesados dispensados; quality gate e segurança continuam ativos |

O escopo compartilhado seleciona core, iic e fisc para compatibilidade com a
topologia histórica. Isso não aciona o workflow fiscal exclusivamente manual.
O job shared-artifacts em tests.yml chama a validação de distribuição; seu
resultado integra o status agregado do IIC. Nenhuma publicação de
release é executada por esse caminho.

Permanece pendente testar o bundle operacional candidato nos consumidores.
A seleção de jobs e a validação local não comprovam execução remota deles.

Para regressão local das ferramentas:

```bash
python3 -m unittest discover -s scripts/tests -v
uv run python scripts/quality_gate.py
```

Validação local não substitui execução dos jobs Docker, banco e CI remota.

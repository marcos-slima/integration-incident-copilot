# IIC — uso diário

Script: [scripts/start-local.sh](../scripts/start-local.sh).

## Iniciar o ambiente

Abra um terminal e execute:

```bash
cd /home/marcos-lima/MyProjects/GitHub/integration-incident-copilot
bash scripts/start-local.sh
```

Espere a mensagem **Ambiente disponível** e abra:

**http://127.0.0.1:8000**

Entre com seu usuário e senha da interface. Mantenha o terminal aberto;
os logs da API aparecem nele.

## O que o script faz

- Inicia Qdrant e os demais serviços **locais** configurados no `.env`:
  PostgreSQL/Grafana, Redis e Neo4j, conforme habilitados.
- Reutiliza o Ollama ativo; se o endereço for o local padrão e ele estiver
  parado, inicia um processo para esta sessão.
- Confere a presença dos modelos configurados e inicia a API nativa.
- Informa que o ambiente está disponível quando `/ready` responde com sucesso.

A rotina atende à UI e ao diagnóstico síncrono. Não inicia o worker da fila
assíncrona. Serviços configurados com endereços externos precisam estar ativos
nesses destinos. A prontidão confirma conectividade; não valida um diagnóstico
completo nem a correção das respostas.

## Encerrar

No terminal do script, pressione **Ctrl+C**. Isso encerra a API e o Ollama
iniciado por ele; um Ollama que já estava ativo continua rodando.

Para também parar os containers deste projeto, preservando os dados:

```bash
docker compose --profile observability --profile async --profile graphrag stop
```

## Se algo faltar

O ambiente deve ter sido preparado uma vez pelo [Guia inicial](GETTING_STARTED.md):
dependências instaladas, `.env` configurado, modelos baixados, documentos
indexados, UI compilada e login criado. Se usar PostgreSQL, as migrações
precisam estar aplicadas.

| Mensagem ou situação | O que fazer |
|---|---|
| Docker indisponível | Inicie o serviço Docker e execute o script novamente |
| Porta 8000 indisponível | Encerre a API anterior, inclusive a do Compose, antes de executar novamente |
| Falta ambiente Python | Execute `uv sync --locked --dev` |
| Falta compilar UI | Execute `npm ci` e depois `npm run build -w @copilot/iic-ui` |
| Modelo ausente | Execute `ollama pull NOME_DO_MODELO` no servidor Ollama configurado |
| API não fica pronta | Confira o erro no terminal e as configurações no guia inicial |

O script preserva o `.env`, os documentos e os volumes. Ele não instala
dependências, baixa modelos, reindexa documentos nem aplica migrações.
Depois de atualizar o código, consulte o guia inicial para as etapas de
atualização necessárias antes de retomar esta rotina.

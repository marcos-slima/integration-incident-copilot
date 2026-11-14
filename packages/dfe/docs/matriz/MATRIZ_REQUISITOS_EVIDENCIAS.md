# Matriz de requisitos e evidências — FISC

| Requisito | Evidência local | Classificação | Limitação |
|---|---|---|---|
| UI própria | `packages/dfe/frontend` | Implementado | fluxo real depende de deployment |
| core desacoplado | `packages/core`, `boundaries.toml` | Implementado | separação física futura |
| NF-e 55/4.00 | `context.py`, schemas nfe | Implementado | somente este recorte |
| XML seguro | `fiscal/xml_tools.py`, testes | Implementado | não prova segurança absoluta |
| XMLDSig | `fiscal/signature.py` | Implementado | cadeia ICP/LCR não verificada |
| base fiscal | `kb.py`, `dfe_kb` | Configurável | Qdrant/modelo/ingestão dependem do ambiente |
| revisão humana | `/incidents/{id}/review`, checkpoint | Configurável | PostgreSQL e Fernet necessários |
| REST/MCP/A2A/Eventos | `main.py`, `mcp`, `a2a`, `events` | Implementado | broker real não validado |
| regras por UF | `jurisdiction` no contexto | Não implementado | campo aceita UF, não é motor tributário |
| NFS-e/CT-e/MDF-e | não encontrados no plugin atual | Roadmap | criar plugins e schemas |
| autorização fiscal | não encontrada | Não implementado | FISC é read-only |

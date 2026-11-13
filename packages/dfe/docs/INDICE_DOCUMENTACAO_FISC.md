# Documentação do FISC

O **Fiscal Incident Support Copilot (FISC)** é o produto fiscal especializado
que reutiliza contratos neutros do `core`, sem importar o IIC e sem executar
ações fiscais.

| Documento | Público | Finalidade |
|---|---|---|
| [Manual do usuário](MANUAL_USUARIO_FISC.md) | Analistas fiscais e AMS | Operar a UI e interpretar o diagnóstico |
| [Processos](PROCESSOS_FISC.md) | Operação, suporte e governança | Padronizar entrada, diagnóstico, revisão e evidência |
| [Arquitetura de solução](ARQUITETURA_FISC.md) | Arquitetos e gestores | Explicar fronteiras, integrações e deployment |
| [Arquitetura de software](ARQUITETURA_SOFTWARE_FISC.md) | Desenvolvimento | Explicar módulos, contratos e testes |
| [Dossiê do produto](DOSSIER_PRODUTO_FISC.md) | Apresentação e decisão | Apresentar problema, valor, escopo, riscos e roadmap |

## Estado de evidência

- **Implementado:** confirmado em código, testes ou artefato de build.
- **Configurável:** existe no código, mas depende de infraestrutura ou segredo do ambiente.
- **Documentado:** descrito como contrato, sem prova de execução contra ambiente externo.
- **Não implementado:** não deve ser apresentado como capacidade atual.

O MVP documentado aqui é de **NF-e modelo 55, leiaute 4.00**. NFS-e, CT-e e
MDF-e exigem plugins, schemas e regras próprios; não são declarados como
suportados pelo runtime atual.

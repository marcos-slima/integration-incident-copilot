# Nível 7 — Perguntas de Segurança

## P7.1 — Como você protege dados sensíveis dos incidentes?

**Resposta curta.** Confidencial por padrão. Texto sem marcação é tratado como confidencial, e dado real de conector sempre é. Dado confidencial só chega a modelos locais ou (no modo `cloud_with_dlp`) a origens cloud explicitamente liberadas **pela URL real**, depois da redação. Se não houver provider elegível, a requisição falha com violação de política em vez de vazar. Dados pessoais são redigidos antes de prompts, traces, grafo e persistência, e a evidência é cifrada em repouso.

**Resposta aprofundada: por que a "origem real" importa.** O rótulo `openai` pode ser a OpenAI ou um gateway corporativo. Decidir pelo rótulo era uma brecha, e um modo desconhecido antes falhava aberto. Agora o gateway resolve o endpoint de verdade, uma allowlist vazia nega, e a decisão acontece **antes** de o cliente ser instanciado (DA-43).

**Trade-offs.** Algumas requisições falham em vez de degradar para um provider inelegível.

**Evidência.** `tests/test_llm_gateway.py::test_confidential_data_never_reaches_cloud_even_when_local_configured_as_primary`; `GET /llm/policy`; ADR-013.

---

## P7.2 — Como a autorização é implementada?

**Resposta curta.** Cada chave abre exatamente uma superfície:
- Chave da API REST/MCP.
- Chave do A2A.
- Chave do Event Mesh.
- Chave de admin.

Pessoas fazem login com um cookie assinado por HMAC, `HttpOnly`/`SameSite=Strict`, aceito só nos endpoints de diagnóstico e revisão. As ferramentas dos agentes são autorizadas contra contratos de capacidade em YAML, negando por padrão. Uma matriz de testes garante que todo endpoint recusa a credencial errada.

**Autocrítica.** Ainda não há papéis de usuário (analista, revisor, admin) nem federação com IdP. Para um piloto corporativo: OIDC (IAS/Entra), papéis e JWT no APIRule.

**Evidência.** `tests/test_rbac_comprehensive.py`; ADR-014; `packages/core/src/app/mcp/policy.py::enforce`.

---

## P7.3 — Como os segredos são gerenciados?

**Resposta curta.** `.env` em desenvolvimento e um Secret do Kubernetes no Kyma; só um template é versionado. As chaves dos providers de LLM ficam no registro, cifradas com Fernet, e a API as devolve mascaradas. O gitleaks roda no pre-commit e no CI.

**Autocrítica, dita antes que encontrem:**
- O histórico foi purgado em 2026-10-21 e o CI varre a árvore e o histórico completo (IIC-AUD-204). Restam as refs ocultas `refs/pull/*` de PRs mergeados, que o GitHub não permite atualizar; o mantenedor aceitou esse risco residual em 2026-10-21, até o GitHub Support as remover. A rotação de credenciais reais continua necessária.
- A chave mestra deveria ficar num cofre de segredos ou KMS externo.

**Evidência.** cap. 10 §10.4; achados S1/S2.

---

## P7.4 — Como você protege a camada de IA?

**Resposta curta.** Primeiro pela estrutura, depois por filtros:
- Nenhuma ferramenta de escrita.
- Conectores chamados pelo código, não pelo modelo.
- Saída para a web desligada por padrão e restrita a sites aprovados por interface.
- Conteúdo não confiável sanitizado e delimitado.
- Confiança com teto e fontes citadas verificadas.
- Toda chamada ao LLM passa por um único gateway, com política, orçamento e auditoria.

---

## P7.5 — O que um pentester encontraria primeiro?

**Resposta curta.** Provavelmente:
1. Autenticação na borda só por chave de API; o APIRule está como `noop`, sem JWT nem mTLS no gateway.
2. Segredos no histórico do git.
3. Nenhum DAST nem varredura de imagem no pipeline.
4. `readOnlyRootFilesystem: false` e nenhuma `NetworkPolicy`.

Tudo isso está na lista priorizada de achados, com as correções.

**Evidência.** cap. 10 §10.10.

---

## P7.6 — Está em conformidade (ISO 27001, SOC 2, LGPD)?

**Resposta curta.** Foi **projetado para** conformidade, não certificado. Existe mapeamento de controles e checklist para ISO 27001 e SOC 2, exportação de relatório de conformidade, minimização de dados (redação), criptografia, proveniência e trilha de auditoria. Para a LGPD, as propriedades relevantes são:
- processamento local;
- nenhum dado pessoal em prompts ou traces;
- dado confidencial não sai para provider fora da allowlist;
- política de retenção ainda pendente.

Certificação é um processo da organização; a arquitetura dá suporte a ele.

**Evidência.** `docs/governance/GRM_MAPPING.md`, `docs/governance/GRM_CHECKLIST.md`; DA-89/90.

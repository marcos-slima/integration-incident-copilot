# Avaliação de Maturidade da Arquitetura

> **Nota de revisão.** Avaliação histórica da revisão indicada no texto. Consulte a [revisão atual](../../REVISAO.md) para as evidências e pendências verificadas.

Escala: **1 Inicial** (ad hoc) → **2 Em desenvolvimento** (práticas existem, mas inconsistentes) → **3 Definida** (documentada, aplicada, repetível) → **4 Gerenciada** (medida e controlada) → **5 Otimizada** (melhorada continuamente a partir de medições).

Avaliado em `cde10c9` (2026-10-21), para um **produto antes da produção**.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#eef4fb","primaryTextColor":"#1a1a1a","primaryBorderColor":"#5b7fa6","lineColor":"#5b7fa6","fontSize":"12px"}}}%%
flowchart LR
    subgraph L2["2 · Em desenvolvimento"]
        direction TB
        BA["Negócio"]
        CL["Cloud"]
        OB["Observabilidade"]
        RE["Confiabilidade"]
        FO["FinOps"]
    end
    subgraph L3["3 · Definida"]
        direction TB
        SA["Solução"]
        DA["Dados"]
        SE["Segurança"]
        DO["DevOps"]
        GO["Governança"]
    end
    subgraph L4["4 · Gerenciada"]
        direction TB
        SW["Software"]
        IN["Integração"]
        AI["IA"]
    end
    classDef d fill:#fff5e6,stroke:#c98a2b,color:#1a1a1a
    classDef f fill:#dce9f7,stroke:#3d6a99,color:#1a1a1a
    classDef m fill:#eef8ee,stroke:#5a9a5a,color:#1a1a1a
    class BA,CL,OB,RE,FO d
    class SA,DA,SE,DO,GO f
    class SW,IN,AI m
```

| Dimensão | Nível | Justificativa | Para chegar ao próximo nível |
|---|---|---|---|
| **Arquitetura de negócio** | 2 Em desenvolvimento | Problema, personas, KPIs e fontes de dados definidos; personas não validadas com usuários; sem piloto nem valor medido | Piloto com linha de base de MTTR; personas validadas |
| **Arquitetura de solução** | 3 Definida | Estilo, princípios e cenários de qualidade explícitos, 21 ADRs, matriz de rastreabilidade; diagramas gerados | Fitness functions de arquitetura medidas em produção |
| **Arquitetura de software** | 4 Gerenciada | Contratos claros, padrões, invariantes impostos por gates, ~1,94 mil testes com 84 % de cobertura | Verificador de tipos, contratos de import, divisão de módulos (TD-01/03) para chegar ao 5 |
| **Arquitetura de integração** | 4 Gerenciada | Contrato canônico, cinco canais, idempotência, circuit breakers, drift de contrato, mapa de cobertura calculado a partir de dados | Validação em ambiente real para todos os conectores; execução com broker real; contexto de trace |
| **Arquitetura de dados** | 3 Definida | Bancos adequados a cada uso, migrations verificadas no CI, garantia append-only, criptografia | Retenção, backups, particionamento; thresholds dependentes do embedding medidos de novo |
| **Arquitetura de IA** | 4 Gerenciada | Desenho determinístico primeiro, seleção de modelo no pipeline real, gate de digest do prompt, gate estatístico do reranker, guardrails testados, política de soberania | Escalonamento calibrado; modelo de produção avaliado; monitoramento online de acurácia |
| **Segurança** | 3 Definida | Políticas fail-closed, credencial por superfície, criptografia, SAST/SCA/varredura de segredos, testes de RBAC | Histórico purgeado (refs de PR residuais); KMS (RT-01/02); IdP + papéis; DAST |
| **Cloud** | 2 Em desenvolvimento | Imagem portável, pacote K8s validado no k3d; Kyma não provisionado; serviços provisionados manualmente | Deploy no Kyma; IaC para o BTP (Terraform `sap/btp`); serviços de dados gerenciados |
| **DevOps** | 3 Definida | CI forte com gates de invariantes, pre-commit, releases; CD manual; sem publicação de imagem | Entrega automatizada com ambientes, SBOM e assinatura |
| **Observabilidade** | 2 Em desenvolvimento | Métricas, traces e dashboards SQL (testados) existem; sem alertas, sem logs centralizados, sem OTel | Alertas + SLOs + envio de logs |
| **Confiabilidade** | 2 Em desenvolvimento | Caminhos de degradação desenhados e testados em unidade; SPOFs conhecidos; sem evidência de carga, caos ou DR | Testes de carga e caos, ensaio de DR, autoescala dos workers |
| **FinOps** | 2 Em desenvolvimento | Orçamento, medição e métricas de custo implementados; sem preços reais carregados, sem dados de gasto | Dados de gasto do piloto; dashboard de custo; preços reais |
| **Governança** | 3 Definida | ~90 DAs com texto, gates sobre o registro de decisões, auditorias independentes com achados rastreados, mapeamento GRC | Resultados das decisões revistos contra métricas (critérios de revisão disparados por dados) |

**Leitura.** A arquitetura está **mais madura no desenho (IA, software, integração) do que na operação (cloud, observabilidade, confiabilidade, FinOps)**. Isso é típico de um produto antes do primeiro piloto em produção, e define o roadmap: os itens de curto prazo do cap. 20 levam todas as dimensões de nível 2 para o nível 3.

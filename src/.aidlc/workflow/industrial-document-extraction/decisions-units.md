# Decision Gate D2 — Decomposition
# Feature: industrial-document-extraction

## Context Summary

- **Projeto**: GenAIIDP v0.5.11 — Brownfield, serverless AWS
- **Stories**: 18 em 4 áreas funcionais (8 High / 7 Medium / 3 Low)
- **Tipo**: Brownfield cross-cutting — toca Lambda de extração, Step Functions, config library, OCR service, assessment Lambda
- **Time**: Médio (4–8 desenvolvedores)
- **Áreas identificadas**: Gráficos/imagens, Configuração industrial, Particionamento de documentos longos, Assessment/NFR

---

## Decisions

### D2-01 — Necessidade de Decomposição

O projeto tem 18 stories em 4 domínios técnicos distintos. A decomposição é recomendada?

**Opções**:
1. Sim — decompor em units independentes (desenvolvimento paralelo)
2. Não — tratar como design único (comprehensive mode)

Answer:
1
---

### D2-02 — Estratégia de Decomposição

Qual estratégia usar para definir os limites das units?

**Opções**:
1. Domain-Driven — cada unit é um domínio técnico coeso (recomendado para este projeto)
2. Layer-Based — separar por camada (OCR, extração, config, infra)
3. User Journey-Based — separar por fluxo de uso (upload manual, upload relatório, upload imagem)
4. Híbrido (especificar)

Answer:
2
---

### D2-03 — Proposta de Units

Com base nos requisitos, as seguintes units são propostas. Confirme, ajuste ou substitua:

**Unit 1 — `chart-extraction`**
Stories: US-08, US-09, US-10, US-11, US-12
Escopo: Ferramenta Strands dedicada para extração de métricas de gráficos (barras, linha, gauges, tabelas em imagem). Integração com `agentic_idp.py`. Classe `industrial-chart-image` no config YAML.
Arquivos afetados: `extraction/tools/chart_extractor.py` (novo), `agentic_idp.py` (extensão), `config_library/unified/industrial-chart-image/`

**Unit 2 — `industrial-config`**
Stories: US-02, US-03, US-04, US-05, US-06, US-07
Escopo: Schemas Pydantic, configs YAML e system prompts para as classes `industrial-error-manual` e `industrial-stoppage-report`. Inclui terminologia técnica industrial e few-shot examples.
Arquivos afetados: `config_library/unified/industrial-error-manual/` (novo), `config_library/unified/industrial-stoppage-report/` (novo), `extraction/industrial_prompts.py` (novo)

**Unit 3 — `page-fan-out`**
Stories: US-01, US-13, US-14, US-15, US-16
Escopo: Mecanismo de particionamento de documentos com >100 páginas. Step Functions Map state, S3 como intermediário de payload, checkpoint por batch, consolidação de resultados. Aplica-se a manuais (~3.000p) e relatórios (~250p).
Arquivos afetados: `src/lambda/` (novo Lambda de particionamento), Step Functions definition (extensão), `lib/idp_common_pkg/` (utilitários de batch)

**Unit 4 — `domain-assessment`**
Stories: US-17, US-18
Escopo: Registro de custo por documento (tokens Bedrock) e assessment com validação de confiança por campo para classes industriais.
Arquivos afetados: `src/lambda/assessment/` (extensão), DynamoDB schema (extensão)

**Opções**:
1. Aprovar as 4 units como propostas
2. Ajustar (especificar mudanças)
3. Propor estrutura diferente

Answer:
1
---

### D2-04 — Dependências entre Units

As dependências propostas são:

- `chart-extraction` → depende de `industrial-config` (precisa da classe `industrial-chart-image` configurada para testar)
- `page-fan-out` → depende de `industrial-config` (precisa das classes configuradas para processar documentos reais)
- `domain-assessment` → depende de `industrial-config` (precisa das classes para habilitar assessment)
- `industrial-config` → sem dependências (pode ser desenvolvida primeiro)

**Opções**:
1. Confirmar dependências como propostas
2. Ajustar (especificar)

Answer:
2
chart-extraction não tem dependencia ele é desacoplado
---

### D2-05 — Sequência de Desenvolvimento

Dado que `industrial-config` não tem dependências, qual a sequência recomendada?

**Opções**:
1. `industrial-config` primeiro → depois `chart-extraction`, `page-fan-out` e `domain-assessment` em paralelo
2. `industrial-config` + `page-fan-out` em paralelo (page-fan-out não precisa de config para desenvolver a infraestrutura) → depois `chart-extraction` e `domain-assessment`
3. Todas em paralelo (aceitar que testes de integração dependem de `industrial-config`)
4. Sequencial: config → chart → page-fan-out → assessment

Answer:
2
---

### D2-06 — Modo de Entrega

Como prefere trabalhar com as units?

**Opções**:
1. Incremental (skip foundation) — projeto Brownfield com convenções estabelecidas, pular foundation e ir direto para design de cada unit
2. Comprehensive — design único para todas as units juntas

Answer:
1
---

## Decisions Summary

| ID | Decisão | Resposta |
|---|---|---|
| D2-01 | Necessidade de decomposição | Sim — 4 units independentes |
| D2-02 | Estratégia | Layer-Based — cada unit é uma camada técnica distinta do stack |
| D2-03 | Units propostas | Aprovadas: `industrial-config`, `chart-extraction`, `page-fan-out`, `domain-assessment` |
| D2-04 | Dependências | `page-fan-out` → `industrial-config`; `domain-assessment` → `industrial-config`; `chart-extraction` → desacoplado (sem dependências) |
| D2-05 | Sequência | `industrial-config` + `page-fan-out` em paralelo → depois `chart-extraction` + `domain-assessment` em paralelo |
| D2-06 | Modo de entrega | Incremental (skip foundation) — Brownfield com convenções estabelecidas |

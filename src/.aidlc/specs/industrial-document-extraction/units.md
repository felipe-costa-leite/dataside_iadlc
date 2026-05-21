# Units of Work — industrial-document-extraction

## Summary

- **Estratégia**: Layer-Based — cada unit representa uma camada técnica distinta do stack GenAIIDP
- **Units**: 4 units — `industrial-config`, `chart-extraction`, `page-fan-out`, `domain-assessment`
- **Distribuição de Stories**: industrial-config: 6, chart-extraction: 5, page-fan-out: 5, domain-assessment: 2
- **Dependências**: 2 identificadas
- **Modo**: Incremental (skip foundation) — convenções Brownfield já estabelecidas
- **Sequência**: Wave 1 (`industrial-config` + `page-fan-out` em paralelo) → Wave 2 (`chart-extraction` + `domain-assessment` em paralelo)

---

## Wave 1 — Fundação Industrial (Paralelo)

### Unit 1: `industrial-config`

**Propósito**: Camada de configuração — define os schemas, prompts e classes de documento para os tipos industriais. É o contrato que as demais units de extração consomem.

**Bounded Context**: Config Library + Extraction Schema Layer

**Stories Atribuídas**:
- US-02 — Extração Estruturada de Catálogo de Erros (High)
- US-03 — Preservação de Terminologia Técnica Industrial (High)
- US-04 — Configuração de Classe `industrial-error-manual` (High)
- US-05 — Extração de Campos de Relatório de Parada (High)
- US-06 — Correlação entre Relatório de Parada e Manual de Erros (Medium)
- US-07 — Configuração de Classe `industrial-stoppage-report` (Medium)

**Arquivos Afetados**:
```
config_library/unified/industrial-error-manual/
  config.yaml          ← novo: schema + model override + few-shot
  schema.py            ← novo: Pydantic model para catálogo de erros

config_library/unified/industrial-stoppage-report/
  config.yaml          ← novo: schema + model override + few-shot
  schema.py            ← novo: Pydantic model para relatório de parada

lib/idp_common_pkg/idp_common/extraction/
  industrial_prompts.py  ← novo: system prompts com vocabulário técnico industrial
```

**Interface Exposta** (consumida por `page-fan-out` e `domain-assessment`):
- Classes de documento: `industrial-error-manual`, `industrial-stoppage-report`
- Schemas Pydantic: `ErrorCatalogEntry`, `StoppageReport`
- Prompts: `INDUSTRIAL_ERROR_SYSTEM_PROMPT`, `INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT`

**Dependências**: Nenhuma

---

### Unit 2: `page-fan-out`

**Propósito**: Camada de orquestração — implementa o mecanismo de particionamento de documentos com >100 páginas, habilitando processamento paralelo via Step Functions Map state com S3 como intermediário de payload.

**Bounded Context**: Orchestration Layer + Step Functions Workflow

**Stories Atribuídas**:
- US-01 — Processamento Paralelo de Páginas de Manual (High)
- US-13 — Particionamento de Documentos com Muitas Páginas (High)
- US-14 — Controle de Concorrência por Tipo de Documento (High)
- US-15 — Monitoramento de Progresso de Documentos Longos (Medium)
- US-16 — Filtragem de Páginas Sem Conteúdo de Erro (Low)

**Arquivos Afetados**:
```
src/lambda/
  document_partitioner/
    handler.py           ← novo: Lambda que recebe PDF, divide em batches, grava no S3
    batch_utils.py       ← novo: utilitários de particionamento e detecção de páginas vazias

src/lambda/
  batch_consolidator/
    handler.py           ← novo: Lambda que agrega resultados de todos os batches

lib/idp_common_pkg/idp_common/
  batch/
    __init__.py          ← novo
    partitioner.py       ← novo: lógica de particionamento (threshold, tamanho de batch)
    consolidator.py      ← novo: lógica de consolidação de resultados parciais
    progress_tracker.py  ← novo: atualização de status no DynamoDB por batch

infrastructure/
  step_functions/        ← extensão: adicionar Map state para fan-out de páginas
  (arquivo CDK existente para Step Functions)
```

**Interface Exposta** (consumida por `domain-assessment`):
- DynamoDB: campos `pages_total`, `pages_completed`, `pages_failed`, `estimated_completion` no registro de documento
- S3: artefatos parciais por batch em `{bucket}/batches/{doc_id}/{batch_id}/result.json`
- S3: artefato consolidado em `{bucket}/results/{doc_id}/result.json`

**Dependências**:
- `industrial-config` (Data) — precisa das classes configuradas para processar documentos reais em testes de integração. O mecanismo de particionamento em si é independente, mas os testes end-to-end requerem as classes.

**Nota de Desenvolvimento**: A infraestrutura de particionamento (Lambda, Step Functions Map state, S3 intermediário) pode ser desenvolvida e testada com documentos genéricos antes de `industrial-config` estar pronta. A dependência é apenas para testes de integração com documentos industriais reais.

---

## Wave 2 — Capacidades Industriais (Paralelo)

### Unit 3: `chart-extraction`

**Propósito**: Camada de extração visual — implementa ferramenta Strands dedicada para interpretação e extração de métricas de gráficos industriais (barras, linha, gauges, tabelas em imagem).

**Bounded Context**: Extraction Tools Layer

**Stories Atribuídas**:
- US-08 — Extração de Métricas de Gráficos de Barras (High)
- US-09 — Extração de Séries Temporais de Gráficos de Linha (Medium)
- US-10 — Extração de Indicadores e Gauges (Medium)
- US-11 — Extração de Tabelas Embutidas em Imagens (Medium)
- US-12 — Configuração de Classe `industrial-chart-image` (Medium)

**Arquivos Afetados**:
```
lib/idp_common_pkg/idp_common/extraction/tools/
  chart_extractor.py     ← novo: @tool Strands para extração de gráficos

lib/idp_common_pkg/idp_common/extraction/
  agentic_idp.py         ← extensão: registrar chart_extractor como tool disponível

config_library/unified/industrial-chart-image/
  config.yaml            ← novo: classe com Bedrock OCR + schema dinâmico por tipo de gráfico
```

**Interface Exposta**:
- Strands tool: `extract_chart(image_bytes, chart_type_hint) → ChartExtractionResult`
- Schemas de saída: `BarChartData`, `LineChartData`, `GaugeData`, `TableImageData`

**Dependências**: Nenhuma — a ferramenta opera sobre bytes de imagem e é agnóstica ao tipo de documento industrial. Pode ser desenvolvida e testada com qualquer imagem contendo gráficos.

---

### Unit 4: `domain-assessment`

**Propósito**: Camada de qualidade — adiciona registro de custo por documento (tokens Bedrock) e assessment de confiança por campo para as classes industriais.

**Bounded Context**: Assessment + Observability Layer

**Stories Atribuídas**:
- US-17 — Custo por Documento (Low)
- US-18 — Validação de Acurácia com Assessment (Low)

**Arquivos Afetados**:
```
src/lambda/assessment/
  handler.py             ← extensão: adicionar lógica de confiança para classes industriais

lib/idp_common_pkg/idp_common/
  assessment/
    industrial_rules.py  ← novo: regras de validação de domínio industrial

infrastructure/
  dynamodb/              ← extensão: adicionar campos bedrock_usage ao schema da tabela
```

**Interface Exposta**:
- DynamoDB: campo `bedrock_usage` com `{input_tokens, output_tokens, cache_read_tokens, cache_write_tokens}` por documento
- DynamoDB: campo `assessment_score` com confiança por campo e flag `low_confidence`

**Dependências**:
- `industrial-config` (Data) — precisa das classes industriais para habilitar assessment específico por classe

---

## Context Map (Relacionamentos entre Units)

```
┌─────────────────────────────────────────────────────────┐
│                    WAVE 1 (Paralelo)                    │
│                                                         │
│  ┌──────────────────────┐   ┌──────────────────────┐   │
│  │   industrial-config  │   │     page-fan-out      │   │
│  │                      │   │                       │   │
│  │  Expõe:              │   │  Expõe:               │   │
│  │  - Classes YAML      │   │  - Map state SF       │   │
│  │  - Schemas Pydantic  │   │  - S3 intermediário   │   │
│  │  - System prompts    │   │  - DynamoDB progress  │   │
│  └──────────┬───────────┘   └──────────┬────────────┘   │
│             │                          │                 │
└─────────────┼──────────────────────────┼─────────────────┘
              │                          │
              ▼ (Data)                   ▼ (Data)
┌─────────────────────────────────────────────────────────┐
│                    WAVE 2 (Paralelo)                    │
│                                                         │
│  ┌──────────────────────┐   ┌──────────────────────┐   │
│  │   chart-extraction   │   │   domain-assessment   │   │
│  │                      │   │                       │   │
│  │  Sem dependências    │   │  Consome:             │   │
│  │  (desacoplado)       │   │  - Classes industriais│   │
│  │                      │   │  - Progress do SF     │   │
│  └──────────────────────┘   └──────────────────────┘   │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**Tipos de Relacionamento**:
- `industrial-config` → `page-fan-out`: **Data** — classes e schemas consumidos em testes de integração
- `industrial-config` → `domain-assessment`: **Data** — classes industriais necessárias para assessment por classe
- `page-fan-out` → `domain-assessment`: **Data** — campos de progresso no DynamoDB consumidos pelo assessment

---

## Sequência de Desenvolvimento Recomendada

```
Sprint 1 (Paralelo):
  ├── industrial-config  [2 devs] — schemas, configs, prompts
  └── page-fan-out       [2 devs] — particionamento, Map state, S3, consolidação

Sprint 2 (Paralelo, após Wave 1):
  ├── chart-extraction   [2 devs] — ferramenta Strands, schemas de gráficos
  └── domain-assessment  [1 dev]  — custo, assessment de confiança
```

---

## Critérios de Conclusão por Unit

| Unit | Critério de Done |
|---|---|
| `industrial-config` | Classes `industrial-error-manual` e `industrial-stoppage-report` processam documentos de amostra com acurácia ≥ 90% |
| `page-fan-out` | Documento de 250 páginas processado em <30 min; documento de 3.000 páginas processado em <4 horas; falha de página não interrompe processamento |
| `chart-extraction` | Gráficos de barras, linha, gauges e tabelas em imagem extraídos com acurácia ≥ 90% em conjunto de teste |
| `domain-assessment` | Custo por documento registrado no DynamoDB; campos com confiança < 0.7 marcados como `low_confidence: true` |

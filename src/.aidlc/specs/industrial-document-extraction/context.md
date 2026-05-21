# Context Assessment — industrial-document-extraction

## Summary

- **Project Type**: Brownfield
- **Stack**: Python 3.12 / AWS Lambda / Step Functions / Bedrock / Textract / React (Cloudscape)
- **Architecture**: Serverless Event-Driven (S3 → Step Functions → Lambda chain)
- **Feature**: Melhorar acurácia de extração para documentos industriais complexos — manuais de máquinas, relatórios de parada de linha e imagens com gráficos
- **Impact**: Extends existing — adiciona capacidades ao pipeline de extração existente sem alterar a arquitetura core
- **Complexity**: High
- **Recommendations**: Personas: No, Units: Yes, NFR: Yes

---

## Project Overview

**GenAIIDP v0.5.11** é um acelerador serverless AWS para Intelligent Document Processing (IDP). Processa documentos via dois modos:

- **Pipeline Mode**: OCR (Textract ou Bedrock) → extração agentica (Strands + Bedrock) → assessment opcional. Controlável, ~70–95% de acurácia dependendo da qualidade do documento.
- **BDA Mode**: Amazon Bedrock Data Automation — processamento black-box, mais rápido, menos configurável.

O projeto já possui infraestrutura robusta para extração de tabelas, OCR de alta resolução, few-shot examples, e retry com backoff exponencial.

---

## Technology Stack

| Camada | Tecnologia |
|---|---|
| Runtime | Python 3.12 |
| Compute | AWS Lambda (~50 funções) |
| Orquestração | AWS Step Functions |
| LLM / Extração | Amazon Bedrock (Claude 3.x, Nova) |
| OCR | Amazon Textract + Bedrock OCR fallback |
| Frontend | React + Cloudscape Design System |
| IaC | AWS CDK (TypeScript) |
| Testes | pytest, moto |
| Observabilidade | AWS Lambda Powertools (structured logging) |

---

## Architecture Pattern

```
S3 Upload
    │
    ▼
Step Functions (Workflow Orchestrator)
    │
    ├── OCR Lambda (Textract ou Bedrock)
    │       └── Saída: texto Markdown por página + confidence data
    │
    ├── Extraction Lambda (Agentic IDP)
    │       ├── Strands Agent com ferramentas:
    │       │     ├── extraction_tool (Pydantic schema validation)
    │       │     ├── apply_json_patches (RFC 6902)
    │       │     ├── parse_table (Markdown table parser determinístico)
    │       │     ├── map_table_to_schema
    │       │     ├── finalize_table_extraction
    │       │     ├── view_image (acesso a páginas como imagem)
    │       │     └── write_buffer_date / patch_buffer_data (extração em lotes)
    │       └── Saída: JSON estruturado validado por Pydantic
    │
    ├── Assessment Lambda (opcional)
    │       └── Segunda passagem LLM para scoring de confiança por campo
    │
    └── Result Lambda → DynamoDB + S3
```

---

## Existing Capabilities (O que já existe)

### Extração de Tabelas
- `table_parser.py`: parser determinístico de tabelas Markdown com lookahead para artefatos de OCR
- Merge automático de tabelas adjacentes com colunas idênticas (recupera splits por quebra de página)
- Cross-reference com dados de confiança do Textract (threshold 95%)
- `map_table_to_schema` + `finalize_table_extraction`: workflow otimizado para tabelas grandes (50+ linhas)

### OCR
- Textract: alta resolução, confidence data por linha, ideal para documentos estruturados
- Bedrock OCR: fallback para documentos com qualidade ruim ou formatos não suportados
- `view_image` tool: o agente pode solicitar visualização de páginas específicas como imagem

### Extração Agentica
- Strands Agent com buffer intermediário para documentos grandes (>50 campos)
- JSON patches (RFC 6902) para atualizações incrementais sem perda de dados
- Checkpoint callback para resume-on-timeout
- `SummarizingConversationManager` para documentos muito longos
- Few-shot examples configuráveis por classe de documento
- Override de modelo por classe (`model_id` no config YAML)
- Prompt caching (Claude) e tool caching (Claude)

### Configuração
- Config YAML por classe de documento em `config_library/`
- Schema Pydantic gerado dinamicamente a partir do config
- `MAX_CONCURRENT` (default 5) para controle de paralelismo
- Retry exponencial até 7x com jitter

---

## Gaps Identificados (O que está faltando)

### 1. Extração de Gráficos e Imagens Técnicas
**Gap crítico**: Não existe ferramenta dedicada para extração de métricas de gráficos (barras, linhas, pizza, scatter). O `view_image` tool existe mas é genérico — o agente vê a imagem mas não tem instrução especializada para interpretar gráficos industriais.

**Impacto**: Documentos com gráficos de produção, tendências de parada, OEE (Overall Equipment Effectiveness) não têm extração estruturada de métricas.

### 2. Terminologia Técnica Industrial
**Gap**: Não existe preset de configuração para domínio industrial. O sistema usa prompts genéricos sem vocabulário técnico (códigos de falha, nomenclatura de equipamentos, unidades de medida industriais como RPM, bar, kPa, °C).

**Impacto**: O LLM pode normalizar ou interpretar erroneamente termos técnicos (ex: "E-Stop" vs "Emergency Stop", códigos de erro proprietários como "F001", "ALM-23").

### 3. Processamento de Manuais de Erros (Página como Unidade Autônoma)
**Gap**: Os manuais de erros têm uma característica específica: **cada página é autossuficiente** — contém um ou mais tipos de erro com suas descrições e causas, sem dependência de contexto de outras páginas. O sistema atual não tem suporte a processamento paralelo por página com schema orientado a catálogo de erros.

**Estrutura típica de uma página**:
```
Código de Erro | Descrição | Causa Provável | Ação Corretiva
F001           | Motor...  | Sobrecarga...  | Verificar...
F002           | Sensor... | Falha...       | Substituir...
```

**Impacto**: Sem um schema específico para catálogo de erros e sem estratégia de fan-out por página, o processamento é sequencial e genérico — perde estrutura e é lento para volumes altos.

**Oportunidade**: Como cada página é independente, é possível processar todas as páginas **em paralelo** (fan-out), o que reduz drasticamente a latência total.

### 4. Escalabilidade para Documentos com ~3.000 Páginas
**Gap crítico**: O sistema atual não foi projetado para documentos com milhares de páginas. Os limites atuais são:
- Lambda timeout: 15 minutos por invocação
- `MAX_CONCURRENT` estático (default 5) — insuficiente para fan-out massivo
- Step Functions tem limite de payload de 256KB — inviável para passar texto de 3.000 páginas
- Sem estratégia de particionamento de documento em lotes de páginas

**Impacto**: Um manual de ~3.000 páginas é inprocessável com a arquitetura atual sem mudanças estruturais. Requer particionamento em batches de páginas, orquestração de Map state no Step Functions, e controle de concorrência por documento.

**Estimativa de volume**: 3.000 páginas × ~2.000 tokens/página = ~6M tokens de input por documento. A custo de Claude 3.5 Sonnet (~$3/1M tokens input), isso representa ~$18 por documento completo — viável, mas requer controle de custo por batch.

### 5. Validação de Domínio Industrial
**Gap**: O assessment atual (segunda passagem LLM) é genérico. Não há validação de regras de negócio industriais (ex: código de erro deve existir no catálogo, valores de sensor devem estar em range físico plausível).

---

## Feature Impact Assessment

### Arquivos Afetados

| Área | Arquivos | Tipo de Mudança |
|---|---|---|
| Ferramentas de extração | `lib/idp_common_pkg/idp_common/extraction/tools/` | Novo arquivo: `chart_extractor.py` |
| Agentic IDP | `lib/idp_common_pkg/idp_common/extraction/agentic_idp.py` | Extensão: integrar nova ferramenta |
| Config library | `config_library/unified/` | Novo: `industrial-manual/`, `industrial-report/` |
| Prompts | `lib/idp_common_pkg/idp_common/extraction/` | Novo: `industrial_prompts.py` |
| Assessment | `src/lambda/assessment/` | Extensão: validação de domínio |
| Testes | `tests/unit/` | Novos testes para cada componente |

### Dependências Externas
- Amazon Bedrock (Claude 3.5 Sonnet ou superior recomendado para interpretação de gráficos)
- Nenhuma nova dependência de biblioteca necessária (PIL já presente para processamento de imagem)

---

## Recommended Workflow

```
       ┌─────────────┐
       │  Context ✅  │
       └──────┬──────┘
              ▼
       ┌──────────────┐
       │ Requirements │
       └──────┬───────┘
              ▼
       ┌───────────────┐
       │ Decomposition │
       └──┬──┬──┬──┬───┘
          │  │  │  │
          ▼  ▼  ▼  ▼
     ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐
     │Unit 1│ │Unit 2│ │Unit 3│ │Unit 4│
     │Chart │ │Indus.│ │Error │ │3000p │
     │Extrac│ │Config│ │Catlog│ │Scale │
     └──┬───┘ └──┬───┘ └──┬───┘ └──┬───┘
        │        │        │        │
        └────────┴────────┴────────┘
                          │
                          ▼
              ┌──────────────────┐
              │ Solutions Review │
              └────────┬─────────┘
                       ▼
              ┌─────────────┐
              │ Code Review │
              └─────────────┘
```

---

## Technical Viability Assessment

### Hipóteses de Viabilidade

| Hipótese | Viabilidade | Risco | Mitigação |
|---|---|---|---|
| Claude 3.5+ consegue extrair métricas de gráficos via `view_image` | Alta | Médio — depende da qualidade da imagem | Testar com amostras reais antes de implementar |
| Terminologia industrial pode ser injetada via system prompt | Alta | Baixo | Config YAML por classe já suporta isso |
| Cada página do manual é autossuficiente → fan-out paralelo por página | Alta | Baixo — arquitetura já suporta Map state | Step Functions Map state com concorrência configurável |
| Relatórios de ~250 páginas e manuais de ~3.000 páginas processáveis com particionamento | Média | Alto — Lambda timeout, payload Step Functions 256KB | Particionamento em batches de 50–100 páginas, S3 como intermediário |
| `MAX_CONCURRENT` dinâmico por tipo de documento melhora throughput | Alta | Baixo | Implementação incremental com fallback para valor estático |
| Validação de domínio reduz falsos positivos no assessment | Alta | Baixo | Regras configuráveis por classe de documento |

### Estimativa de Custo (por documento)

| Tipo | Páginas | Frequência | Custo Estimado (Bedrock) |
|---|---|---|---|
| Relatório de parada | ~250 páginas | Diário (até 100/dia) | ~$1.50–$2.50 por relatório |
| Manual de erros | ~3.000 páginas | Anual (1×/ano) | ~$18–$25 (sem caching) / ~$4–$6 (com prompt caching) |
| Imagem com gráfico | 1–5 páginas | Sob demanda | $0.02–$0.10 por imagem |

*Baseado em Claude 3.5 Sonnet pricing (~$3/1M tokens input). Prompt caching pode reduzir 60–80% em páginas com estrutura repetitiva (catálogo de erros tem padrão uniforme — alto potencial de cache). Volume de pico diário: 100 relatórios × 250 páginas = 25.000 páginas/dia.*

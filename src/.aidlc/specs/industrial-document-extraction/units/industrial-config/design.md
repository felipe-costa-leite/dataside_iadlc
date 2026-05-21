# Design: industrial-config
# Unit: industrial-config
# Feature: industrial-document-extraction

## Summary

- **Architecture**: Config-as-Code — schemas YAML + JSON Schema inline, Pydantic gerado dinamicamente. Padrão Brownfield do GenAIIDP.
- **Stack**: Python 3.12 / Amazon Bedrock Nova 2 Lite / config YAML / Pydantic
- **Componentes**: 3 — `industrial-error-manual` config, `industrial-stoppage-report` config, `industrial_prompts.py`
- **Entidades**: 2 — `ErrorCatalogEntry`, `StoppageReport`
- **Endpoints**: Nenhum — unit é puramente de configuração (sem Lambda própria)
- **Integrações**: Consumida por `page-fan-out` (classes e schemas) e `domain-assessment` (classes para assessment)
- **Testes**: Integração com amostras reais (pytest, credenciais AWS em dev)
- **Decisões-chave**: Nova 2 Lite (amazon.nova-2-lite-v1:0) como modelo, todos os 6 campos obrigatórios, FUZZY para todos os campos, prompt caching habilitado (suportado até 20K tokens)

---

## Architecture

**Padrão**: Config-as-Code — cada classe de documento é definida por um `config.yaml` com JSON Schema inline e `x-aws-idp-*` extensions. O pipeline GenAIIDP carrega a config dinamicamente e gera o modelo Pydantic em runtime.

```
config_library/unified/
  industrial-error-manual/
    config.yaml          ← schema + model override + system prompt + cachepoint
  industrial-stoppage-report/
    config.yaml          ← schema + model override + system prompt + cachepoint

lib/idp_common_pkg/idp_common/extraction/
  industrial_prompts.py  ← constantes de system prompt reutilizáveis

Pipeline de extração (existente):
  ExtractionService._get_class_schema(class_label)
      └── lê config.yaml da classe
          └── gera Pydantic model dinamicamente
              └── invoca Bedrock Nova Lite com system prompt industrial
```

---

## Componentes

### `config_library/unified/industrial-error-manual/config.yaml`

- **Propósito**: Define a classe `industrial-error-manual` — schema, modelo, system prompt e cachepoint para manuais de catálogo de erros.
- **Tecnologia**: YAML + JSON Schema Draft 2020-12 + `x-aws-idp-*` extensions
- **Responsabilidades**:
  - Declarar `model_id: amazon.nova-2-lite-v1:0` como override por classe
  - Definir schema com array `errors[]` contendo 6 campos obrigatórios
  - Definir `evaluation_method: FUZZY` para todos os campos
  - Incluir `<<CACHEPOINT>>` no system prompt para prompt caching (Nova 2 Lite suporta até 20K tokens de cache)
  - Habilitar `chat: enabled: true`
- **Expõe**: Classe `industrial-error-manual` consumível pelo pipeline GenAIIDP
- **Consome**: Nada — é folha na hierarquia de dependências

---

### `config_library/unified/industrial-stoppage-report/config.yaml`

- **Propósito**: Define a classe `industrial-stoppage-report` — schema, modelo e system prompt para relatórios de parada de linha.
- **Tecnologia**: YAML + JSON Schema Draft 2020-12 + `x-aws-idp-*` extensions
- **Responsabilidades**:
  - Declarar `model_id: amazon.nova-2-lite-v1:0`
  - Definir schema com 8 campos do relatório de parada
  - Incluir `<<CACHEPOINT>>` no system prompt (Nova 2 Lite suporta até 20K tokens de cache)
  - Garantir que `operator_node` seja extraído verbatim para correlação com `component` do manual
- **Expõe**: Classe `industrial-stoppage-report` consumível pelo pipeline GenAIIDP
- **Consome**: Nada

---

### `lib/idp_common_pkg/idp_common/extraction/industrial_prompts.py`

- **Propósito**: Centraliza as constantes de system prompt para domínio industrial, evitando duplicação entre as classes.
- **Tecnologia**: Python 3.12 — módulo de constantes
- **Responsabilidades**:
  - Exportar `INDUSTRIAL_ERROR_SYSTEM_PROMPT` — instrução de preservação verbatim de terminologia técnica
  - Exportar `INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT` — instrução para extração de campos de parada com correlação
  - Incluir `<<CACHEPOINT>>` como marcador de cache no texto do prompt
- **Expõe**: Constantes de string importáveis pelos configs YAML via referência ou diretamente em testes
- **Consome**: Nada

---

## Data Model

### `ErrorCatalogEntry` (schema inline no config.yaml)

| Campo | Tipo | Obrigatório | Evaluation Method | Descrição |
|-------|------|-------------|-------------------|-----------|
| `component` | string | Sim | FUZZY | Nome do componente/subsistema (ex: "Axis X1", "Drive Unit A") |
| `error_number` | string | Sim | FUZZY | Código de erro proprietário (ex: "F001", "ALM-23") |
| `error_class` | string | Sim | FUZZY | Classe/categoria do erro (ex: "Warning", "Fault", "Alarm") |
| `error_text` | string | Sim | FUZZY | Descrição textual do erro, preservada verbatim |
| `cause` | string | Sim | FUZZY | Causa provável do erro |
| `action` | string | Sim | FUZZY | Ação corretiva recomendada |

**Schema root**: `{ "errors": [ ErrorCatalogEntry, ... ] }` — array plano, sem metadados de página (cada invocação já é uma página).

**Nota**: Todos os 6 campos são `required` no JSON Schema. Campos ausentes no documento devem retornar `null` (não omitir a chave), conforme US-02.

---

### `StoppageReport` (schema inline no config.yaml)

| Campo | Tipo | Obrigatório | Evaluation Method | Descrição |
|-------|------|-------------|-------------------|-----------|
| `come` | string (datetime) | Sim | FUZZY | Timestamp de início da parada |
| `gone` | string (datetime) | Sim | FUZZY | Timestamp de fim da parada |
| `group_name` | string | Sim | FUZZY | Grupo/linha de produção afetada |
| `comment` | string | Sim | FUZZY | Comentário completo (pode conter error_number + error_text) |
| `priority` | string | Sim | FUZZY | Prioridade da parada |
| `seconds` | integer | Sim | FUZZY | Duração em segundos |
| `operator_name` | string | Sim | FUZZY | Nome do operador responsável |
| `operator_node` | string | Sim | FUZZY | Nó/componente operado — preservado verbatim para correlação com `component` do manual |

**Nota de correlação**: `operator_node` deve ser extraído exatamente como aparece no documento para permitir join com `component` de `ErrorCatalogEntry` (US-06).

---

## System Prompts

### `INDUSTRIAL_ERROR_SYSTEM_PROMPT`

```
You are an expert in industrial machinery documentation and error catalog extraction.

Your task is to extract structured error information from industrial machine manuals.
Each page contains one or more error entries in a tabular or structured format.

CRITICAL RULES — TERMINOLOGY PRESERVATION:
- Extract text EXACTLY as it appears in the document. Never normalize, expand, or translate technical codes.
- Preserve manufacturer nomenclature verbatim (e.g., "F001", "ALM-23", "E-Stop", "Axis X1").
- Do NOT expand abbreviations (e.g., keep "RPM" as "RPM", not "revolutions per minute").
- Do NOT translate error codes or component names.
- Do NOT normalize component names (e.g., keep "Drive Unit A" as-is, not "Drive Unit Alpha").
- If a field is not present in the document, return null for that field — do not omit the key.

<<CACHEPOINT>>

Extract all error entries from the page and return them as a JSON array under the key "errors".
Each entry must contain: component, error_number, error_class, error_text, cause, action.
```

### `INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT`

```
You are an expert in industrial production stoppage report analysis.

Your task is to extract structured stoppage event data from production line stoppage reports.

CRITICAL RULES — FIELD EXTRACTION:
- Extract text EXACTLY as it appears in the document.
- Preserve operator_node verbatim — this field is used to correlate with component names in error manuals.
- Extract the complete comment field without truncation, even if it contains error codes and descriptions.
- Datetime fields (come, gone) should be extracted in the format they appear in the document.
- If a field is not present, return null — do not omit the key.

<<CACHEPOINT>>

Extract the stoppage event data and return a JSON object with fields:
come, gone, group_name, comment, priority, seconds, operator_name, operator_node.
```

---

## Implementation

### Estrutura de Diretórios

```
config_library/unified/
├── industrial-error-manual/
│   └── config.yaml                          ← NOVO
└── industrial-stoppage-report/
    └── config.yaml                          ← NOVO

lib/idp_common_pkg/idp_common/extraction/
├── __init__.py                              (existente — sem alteração)
├── agentic_idp.py                           (existente — sem alteração nesta unit)
├── models.py                                (existente — sem alteração)
├── service.py                               (existente — sem alteração)
└── industrial_prompts.py                    ← NOVO

lib/idp_common_pkg/tests/
└── unit/
    └── extraction/
        └── test_industrial_config.py        ← NOVO (testes de integração)
```

### Convenções

- **Arquivos**: snake_case para Python, kebab-case para diretórios de config
- **Config YAML**: seguir padrão `bank-statement-sample/config.yaml` — `use_bda: false`, `chat.enabled: true`, `classes[]` com JSON Schema inline
- **JSON Schema**: Draft 2020-12, `$id` = nome da classe, `x-aws-idp-document-type` = nome da classe
- **Testes**: pytest com credenciais AWS reais em ambiente de dev; fixtures de páginas sintéticas para CI

### Setup de Dev

```bash
# Instalar dependências do pacote
cd lib/idp_common_pkg
pip install -e ".[dev]"

# Rodar testes de integração (requer credenciais AWS)
pytest tests/unit/extraction/test_industrial_config.py -v

# Validar config YAML contra schema do GenAIIDP
python config_library/test_config_library.py
```

---

## Non-Functional Requirements

- **Acurácia**: ≥ 90% em todos os campos, medida contra ground truth de amostra validada (US-02, US-05)
- **Custo**: Prompt caching habilitado via `<<CACHEPOINT>>` — Nova 2 Lite suporta até 20K tokens de cache, reduzindo 60–80% do custo em invocações repetidas. Custo base: ~$0.30/1M input tokens, ~$2.50/1M output tokens.
- **Modelo**: `amazon.nova-2-lite-v1:0` — override por classe, sem impacto no modelo padrão do sistema. Context window de 1M tokens, multimodal (text, image, video, document).
- **Compatibilidade**: Zero breaking changes — unit adiciona novas classes sem alterar classes existentes ou código do pipeline

---

## Traceability

| Requisito | Componente | Arquivo | Entidade |
|-----------|-----------|---------|----------|
| US-02 — Extração estruturada de catálogo de erros | `industrial-error-manual` config | `config_library/unified/industrial-error-manual/config.yaml` | `ErrorCatalogEntry` |
| US-03 — Preservação de terminologia técnica | `industrial_prompts.py` | `extraction/industrial_prompts.py` | — |
| US-04 — Configuração de classe `industrial-error-manual` | `industrial-error-manual` config | `config_library/unified/industrial-error-manual/config.yaml` | `ErrorCatalogEntry` |
| US-05 — Extração de campos de relatório de parada | `industrial-stoppage-report` config | `config_library/unified/industrial-stoppage-report/config.yaml` | `StoppageReport` |
| US-06 — Correlação entre relatório e manual | `industrial-stoppage-report` config | `config_library/unified/industrial-stoppage-report/config.yaml` | `StoppageReport.operator_node` |
| US-07 — Configuração de classe `industrial-stoppage-report` | `industrial-stoppage-report` config | `config_library/unified/industrial-stoppage-report/config.yaml` | `StoppageReport` |

---

## Open Questions & Risks

| # | Questão/Risco | Impacto | Status |
|---|--------------|---------|--------|
| 1 | ~~Amazon Nova 2 Lite suporta `<<CACHEPOINT>>` para prompt caching?~~ | ~~Médio~~ | ✅ **Resolvido** — Nova 2 Lite suporta prompt caching até 20K tokens ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html)) |
| 2 | Formato exato de `come`/`gone` nos relatórios reais — ISO 8601 ou formato proprietário? | Baixo — campo extraído verbatim, sem parsing | Aberto |
| 3 | `operator_node` e `component` têm correspondência exata nos documentos reais ou há variações de nomenclatura? | Alto — se houver variações, correlação downstream falha | Aberto — validar com amostra real |

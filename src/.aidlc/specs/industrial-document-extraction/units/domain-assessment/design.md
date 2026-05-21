# Design: domain-assessment
# Unit: domain-assessment
# Feature: industrial-document-extraction

## Summary

- **Architecture**: Serverless Event-Driven — Lambda + Bedrock (Claude) + S3 como intermediário
- **Stack**: Python 3.12 / AWS Lambda / Bedrock / S3 / DynamoDB
- **Componentes**: 3 — `domain_classifier` Lambda, `domain_classifier.py` (lib), `domain_assessor.py` (lib)
- **Entidades**: 2 — `DomainClassification`, `DomainAssessment`
- **Endpoints**: Nenhum — acionado pelo Step Functions existente após chart-extraction
- **Integrações**: Step Functions (orquestração), S3 (intermediário), Bedrock (LLM), DynamoDB (metadados)
- **Testes**: Unitários com mocks (pytest + moto)
- **Decisões-chave**: Classificação via Bedrock Claude, extração de domínio específico (máquinas, paradas, etc.), fallback para genérico se confiança < 0.6

---

## Architecture

**Padrão**: LLM-based classification com fallback. O `domain_classifier` analisa o documento consolidado e classifica o domínio (máquina específica, tipo de parada, etc.). Resultados com baixa confiança são marcados para revisão manual.

```
S3 Upload (PDF processado pelo page-fan-out + chart-extraction)
        │
        ▼
Step Functions (existente)
        │
        ├── [NOVO] domain_classifier Lambda
        │       ├── Recebe documento consolidado (texto + gráficos)
        │       ├── Chama Bedrock Claude para análise de domínio
        │       ├── Extrai: machine_type, failure_mode, severity, domain_category
        │       ├── Calcula confidence score
        │       ├── Se confidence < 0.6: marca para manual review
        │       └── Grava resultado em S3:
        │             s3://{bucket}/domain/{doc_id}/assessment.json
        │
        └── [NOVO] domain_assessor (parte do batch_consolidator existente)
                ├── Lê assessment.json
                ├── Agrega em sumário: {domain_category, machine_type, failure_mode, 
                │     severity, confidence, needs_review}
                └── Grava em resultado final
```

---

## Componentes

### `src/src/lambda/domain_classifier/index.py`

- **Propósito**: Classifica o domínio de um documento usando Bedrock Claude.
- **Tecnologia**: Python 3.12, boto3, AWS Lambda Powertools
- **Responsabilidades**:
  - Receber evento com `{doc_id, consolidated_text_s3_uri, chart_summary_s3_uri}`
  - Ler texto consolidado do S3
  - Ler sumário de gráficos do S3
  - Construir prompt para Bedrock Claude com contexto do documento
  - Chamar Bedrock `invoke_model()` com modelo Claude
  - Parsear resposta para extrair: `machine_type`, `failure_mode`, `severity`, `domain_category`
  - Calcular confidence score baseado em resposta do modelo
  - Se confidence < `MIN_CLASSIFICATION_CONFIDENCE` (env var, default: 0.6): marcar para manual review
  - Gravar resultado em `s3://{bucket}/domain/{doc_id}/assessment.json`
  - Retornar `{domain_category, machine_type, failure_mode, severity, confidence, needs_review}`
- **Expõe**: Classificação de domínio
- **Consome**: S3 (texto consolidado, sumário de gráficos), Bedrock (LLM)

---

### `lib/idp_common_pkg/idp_common/domain/domain_classifier.py`

- **Propósito**: Lógica pura de classificação de domínio — sem dependências AWS. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `parse_bedrock_response(response: dict, min_confidence: float = 0.6) -> ClassificationResult`
  - Retornar `ClassificationResult(domain_category, machine_type, failure_mode, severity, confidence, needs_review)`
  - Extrair campos estruturados da resposta do modelo
  - Validar valores contra lista de categorias conhecidas
  - Calcular confidence score
- **Expõe**: `parse_bedrock_response()`, `ClassificationResult`
- **Consome**: Nada

---

### `lib/idp_common_pkg/idp_common/domain/domain_assessor.py`

- **Propósito**: Lógica pura de avaliação de domínio — sem dependências AWS. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `assess_domain(classification: ClassificationResult, document_metadata: dict) -> AssessmentResult`
  - Retornar `AssessmentResult(domain_category, machine_type, failure_mode, severity, confidence, assessment_notes)`
  - Aplicar regras de negócio baseadas em domínio
  - Gerar notas de avaliação
- **Expõe**: `assess_domain()`, `AssessmentResult`
- **Consome**: Nada

---

## Data Model

### `DomainClassification` (S3: `domain/{doc_id}/assessment.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `doc_id` | string | ID do documento |
| `domain_category` | string | Categoria de domínio: `machine-manual`, `stoppage-report`, `maintenance-log`, `other` |
| `machine_type` | string | Tipo de máquina (ex: `CNC-Lathe`, `Hydraulic-Press`, `Assembly-Robot`) |
| `failure_mode` | string | Modo de falha (ex: `spindle-vibration`, `pressure-drop`, `servo-error`) |
| `severity` | string | Severidade: `critical`, `high`, `medium`, `low` |
| `confidence` | float | Confiança da classificação (0.0-1.0) |
| `status` | string | `success` \| `needs_review` |
| `classification_timestamp` | string (ISO 8601) | Timestamp da classificação |

---

### `DomainAssessment` (S3: `results/{doc_id}/assessment.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `domain_category` | string | Categoria de domínio |
| `machine_type` | string | Tipo de máquina |
| `failure_mode` | string | Modo de falha |
| `severity` | string | Severidade |
| `confidence` | float | Confiança geral |
| `assessment_notes` | string | Notas de avaliação |
| `needs_review` | boolean | Requer revisão manual |

---

## Implementation

### Estrutura de Diretórios

```
src/src/lambda/
└── domain_classifier/
    └── index.py                          ← NOVO

lib/idp_common_pkg/idp_common/
└── domain/
    ├── __init__.py                       ← NOVO
    ├── domain_classifier.py              ← NOVO
    └── domain_assessor.py                ← NOVO

lib/idp_common_pkg/tests/unit/
└── domain/
    ├── __init__.py                       ← NOVO
    ├── test_domain_classifier.py         ← NOVO
    └── test_domain_assessor.py           ← NOVO
```

### Variáveis de Ambiente (domain_classifier)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `BEDROCK_MODEL_ID` | `anthropic.claude-3-sonnet-20240229-v1:0` | ID do modelo Bedrock |
| `MIN_CLASSIFICATION_CONFIDENCE` | `0.6` | Confiança mínima para aceitar classificação |
| `WORKING_BUCKET` | — | Bucket S3 para resultados |
| `LOG_LEVEL` | `INFO` | Nível de log |

### Convenções

- **Arquivos Lambda**: `index.py` (padrão do projeto)
- **Módulos lib**: snake_case, docstrings Google style
- **S3 paths**: `domain/{doc_id}/assessment.json`
- **Testes**: pytest + moto para mock de S3; sem chamadas reais Bedrock no CI

---

## Non-Functional Requirements

- **Throughput**: 3.000 documentos em <24h com `MaxConcurrency=10` → ~2.4 docs/min
- **Accuracy**: Classificação com confidence >= 0.6; documentos com confidence < 0.6 marcados para revisão manual
- **Isolamento de falhas**: falha na classificação de um documento não interrompe o pipeline
- **Idempotência**: re-execução de um documento sobrescreve o `assessment.json` existente sem duplicar dados
- **Compatibilidade**: documentos sem contexto de domínio continuam no fluxo com `domain_category=other`

---

## Traceability

| Requisito | Componente | Arquivo |
|-----------|-----------|---------|
| US-17 — Classificação de domínio | `domain_classifier` Lambda | `src/lambda/domain_classifier/index.py` |
| US-18 — Identificação de tipo de máquina | `domain_classifier.py` (lib) | `domain/domain_classifier.py` |
| US-19 — Detecção de modo de falha | `domain_classifier.py` (lib) | `domain/domain_classifier.py` |
| US-20 — Avaliação de severidade | `domain_assessor.py` (lib) | `domain/domain_assessor.py` |

---

## Open Questions & Risks

| # | Questão/Risco | Impacto | Status |
|---|--------------|---------|--------|
| 1 | Bedrock Claude consegue classificar domínios com precisão suficiente? Pode precisar de fine-tuning. | Alto — pode exigir modelo customizado | Aberto |
| 2 | Prompt engineering para extração de campos estruturados — qual é o melhor formato? | Médio — pode exigir iteração | Aberto |
| 3 | Limite de concorrência Bedrock pode ser atingido com 10 lambdas paralelos? | Médio — verificar service quotas | Aberto |


# Design: chart-extraction
# Unit: chart-extraction
# Feature: industrial-document-extraction

## Summary

- **Architecture**: Serverless Event-Driven — Lambda + Vision API (AWS Rekognition ou local model) + S3 como intermediário
- **Stack**: Python 3.12 / AWS Lambda / Rekognition Custom Labels / S3 / DynamoDB
- **Componentes**: 4 — `chart_detector` Lambda, `chart_extractor` Lambda, `chart_detector.py` (lib), `chart_extractor.py` (lib)
- **Entidades**: 2 — `ChartMetadata`, `ChartData`
- **Endpoints**: Nenhum — acionado pelo Step Functions existente após page-fan-out
- **Integrações**: Step Functions (orquestração), S3 (intermediário), Rekognition (detecção), DynamoDB (metadados)
- **Testes**: Unitários com mocks (pytest + moto)
- **Decisões-chave**: Detecção via Rekognition Custom Labels, extração de eixos/valores via OCR + heurística, fallback para manual review se confidence < 0.7

---

## Architecture

**Padrão**: Sequential processing com fallback. O `chart_detector` identifica gráficos em cada página. O `chart_extractor` extrai dados estruturados (eixos, valores, legendas). Resultados com baixa confiança são marcados para revisão manual.

```
S3 Upload (PDF processado pelo page-fan-out)
        │
        ▼
Step Functions (existente)
        │
        ├── [NOVO] chart_detector Lambda (por página)
        │       ├── Recebe página em formato imagem (S3)
        │       ├── Chama Rekognition Custom Labels para detectar gráficos
        │       ├── Retorna lista de {chart_id, chart_type, confidence, bounding_box}
        │       └── Grava metadados em S3:
        │             s3://{bucket}/charts/{doc_id}/{page_id}/charts.json
        │
        ├── [NOVO] chart_extractor Lambda (por gráfico detectado)
        │       ├── Recebe chart_id e bounding_box
        │       ├── Extrai região do gráfico da imagem
        │       ├── Aplica OCR (Textract) para ler eixos e valores
        │       ├── Aplica heurística para estruturar dados:
        │       │     - Eixo X: valores horizontais
        │       │     - Eixo Y: valores verticais
        │       │     - Legenda: cores/símbolos
        │       ├── Calcula confidence score (média de OCR + detecção)
        │       ├── Se confidence < 0.7: marca para manual review
        │       └── Grava resultado em S3:
        │             s3://{bucket}/charts/{doc_id}/{page_id}/{chart_id}/data.json
        │
        └── [NOVO] chart_consolidator (parte do batch_consolidator existente)
                ├── Lista todos os charts/{doc_id}/*/data.json no S3
                ├── Agrega em sumário: {total_charts_detected, total_charts_extracted, 
                │     charts_for_manual_review, extraction_confidence_avg}
                └── Grava em resultado final
```

---

## Componentes

### `src/src/lambda/chart_detector/index.py`

- **Propósito**: Detecta gráficos em uma página usando Rekognition Custom Labels.
- **Tecnologia**: Python 3.12, boto3, AWS Lambda Powertools
- **Responsabilidades**:
  - Receber evento com `{doc_id, page_id, page_image_s3_uri, rekognition_model_arn}`
  - Chamar Rekognition `detect_custom_labels()` com modelo treinado
  - Filtrar detecções com confidence >= `MIN_DETECTION_CONFIDENCE` (env var, default: 0.5)
  - Para cada gráfico detectado: gerar `chart_id` como `chart_{page_id}_{index:03d}`
  - Estruturar resultado: `{chart_id, chart_type, confidence, bounding_box: {x, y, width, height}}`
  - Gravar lista de gráficos em `s3://{bucket}/charts/{doc_id}/{page_id}/charts.json`
  - Retornar lista de chart descriptors para o próximo Lambda
- **Expõe**: Lista de chart descriptors
- **Consome**: S3 (imagem da página), Rekognition (detecção)

---

### `src/src/lambda/chart_extractor/index.py`

- **Propósito**: Extrai dados estruturados de um gráfico detectado.
- **Tecnologia**: Python 3.12, boto3, Textract, AWS Lambda Powertools
- **Responsabilidades**:
  - Receber evento com `{doc_id, page_id, chart_id, chart_type, bounding_box, page_image_s3_uri}`
  - Extrair região do gráfico da imagem usando bounding_box
  - Chamar Textract `detect_document_text()` na região extraída
  - Aplicar heurística para estruturar dados:
    - Identificar eixos (X horizontal, Y vertical)
    - Extrair valores numéricos e labels
    - Identificar legenda (cores, símbolos)
  - Calcular confidence score: `(rekognition_confidence + textract_confidence) / 2`
  - Se confidence < `MIN_EXTRACTION_CONFIDENCE` (env var, default: 0.7): marcar para manual review
  - Gravar resultado em `s3://{bucket}/charts/{doc_id}/{page_id}/{chart_id}/data.json`
  - Retornar `{chart_id, status: success|needs_review, data, confidence}`
- **Expõe**: Dados estruturados do gráfico
- **Consome**: S3 (imagem), Textract (OCR), Rekognition (confidence)

---

### `lib/idp_common_pkg/idp_common/chart/chart_detector.py`

- **Propósito**: Lógica pura de detecção de gráficos — sem dependências AWS. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `parse_rekognition_response(response: dict, min_confidence: float = 0.5) -> DetectionResult`
  - Retornar `DetectionResult(charts: list[Chart], detection_count: int)`
  - Cada `Chart`: `{chart_id, chart_type, confidence, bounding_box}`
  - Filtrar por confidence mínima
- **Expõe**: `parse_rekognition_response()`, `DetectionResult`, `Chart`
- **Consome**: Nada

---

### `lib/idp_common_pkg/idp_common/chart/chart_extractor.py`

- **Propósito**: Lógica pura de extração de dados de gráficos — sem dependências AWS. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `extract_chart_data(textract_response: dict, chart_type: str) -> ExtractionResult`
  - Retornar `ExtractionResult(axes, values, legend, confidence, needs_review)`
  - Aplicar heurística para estruturar dados baseado em `chart_type` (bar, line, pie, scatter, etc.)
  - Calcular confidence score
  - Marcar para revisão se confidence < threshold
- **Expõe**: `extract_chart_data()`, `ExtractionResult`
- **Consome**: Nada

---

## Data Model

### `ChartMetadata` (S3: `charts/{doc_id}/{page_id}/charts.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `doc_id` | string | ID do documento |
| `page_id` | string | ID da página |
| `charts` | list[object] | Array de gráficos detectados |
| `charts[].chart_id` | string | ID único do gráfico |
| `charts[].chart_type` | string | Tipo: `bar`, `line`, `pie`, `scatter`, `table`, `other` |
| `charts[].confidence` | float | Confiança da detecção (0.0-1.0) |
| `charts[].bounding_box` | object | `{x, y, width, height}` em pixels |
| `detection_timestamp` | string (ISO 8601) | Timestamp da detecção |

---

### `ChartData` (S3: `charts/{doc_id}/{page_id}/{chart_id}/data.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `chart_id` | string | ID do gráfico |
| `chart_type` | string | Tipo do gráfico |
| `axes` | object | `{x: {label, values}, y: {label, values}}` |
| `values` | list[object] | Array de pontos de dados extraídos |
| `legend` | list[object] | Array de `{label, color, symbol}` |
| `confidence` | float | Confiança da extração (0.0-1.0) |
| `status` | string | `success` \| `needs_review` |
| `extraction_timestamp` | string (ISO 8601) | Timestamp da extração |

---

## Implementation

### Estrutura de Diretórios

```
src/src/lambda/
├── chart_detector/
│   └── index.py                          ← NOVO
└── chart_extractor/
    └── index.py                          ← NOVO

lib/idp_common_pkg/idp_common/
└── chart/
    ├── __init__.py                       ← NOVO
    ├── chart_detector.py                 ← NOVO
    └── chart_extractor.py                ← NOVO

lib/idp_common_pkg/tests/unit/
└── chart/
    ├── __init__.py                       ← NOVO
    ├── test_chart_detector.py            ← NOVO
    └── test_chart_extractor.py           ← NOVO
```

### Variáveis de Ambiente (chart_detector)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `REKOGNITION_MODEL_ARN` | — | ARN do modelo Custom Labels treinado |
| `MIN_DETECTION_CONFIDENCE` | `0.5` | Confiança mínima para aceitar detecção |
| `WORKING_BUCKET` | — | Bucket S3 para metadados |
| `LOG_LEVEL` | `INFO` | Nível de log |

### Variáveis de Ambiente (chart_extractor)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `MIN_EXTRACTION_CONFIDENCE` | `0.7` | Confiança mínima para aceitar extração |
| `WORKING_BUCKET` | — | Bucket S3 para resultados |
| `LOG_LEVEL` | `INFO` | Nível de log |

### Convenções

- **Arquivos Lambda**: `index.py` (padrão do projeto)
- **Módulos lib**: snake_case, docstrings Google style
- **S3 paths**: `charts/{doc_id}/{page_id}/charts.json` e `charts/{doc_id}/{page_id}/{chart_id}/data.json`
- **Testes**: pytest + moto para mock de S3; sem chamadas reais Rekognition/Textract no CI

---

## Non-Functional Requirements

- **Throughput**: 3.000 páginas com média 2 gráficos/página = 6.000 gráficos em <8h com `MaxConcurrency=20` → ~24min/1000 gráficos
- **Accuracy**: Detecção com confidence >= 0.5, extração com confidence >= 0.7; gráficos com confidence < 0.7 marcados para revisão manual
- **Isolamento de falhas**: falha na detecção de um gráfico não interrompe a página; falha na extração não interrompe o documento
- **Idempotência**: re-execução de um gráfico sobrescreve o `data.json` existente sem duplicar dados
- **Compatibilidade**: páginas sem gráficos continuam no fluxo sem erro

---

## Traceability

| Requisito | Componente | Arquivo |
|-----------|-----------|---------|
| US-08 — Detecção de gráficos | `chart_detector` Lambda | `src/lambda/chart_detector/index.py` |
| US-09 — Extração de dados de gráficos | `chart_extractor` Lambda | `src/lambda/chart_extractor/index.py` |
| US-10 — Suporte a múltiplos tipos de gráficos | `chart_extractor.py` (heurística por tipo) | `chart/chart_extractor.py` |
| US-11 — Confiança de extração | `chart_extractor` (confidence score) | `src/lambda/chart_extractor/index.py` |
| US-12 — Revisão manual de gráficos com baixa confiança | `chart_extractor` (status=needs_review) | `src/lambda/chart_extractor/index.py` |

---

## Open Questions & Risks

| # | Questão/Risco | Impacto | Status |
|---|--------------|---------|--------|
| 1 | Modelo Rekognition Custom Labels já treinado? Se não, quanto tempo para treinar? | Alto — pode bloquear implementação | Aberto |
| 2 | Textract consegue extrair valores de gráficos com precisão suficiente? Pode precisar de modelo customizado. | Médio — pode exigir fallback para OCR genérico | Aberto |
| 3 | Limite de concorrência Rekognition/Textract pode ser atingido com 20 lambdas paralelos? | Médio — verificar service quotas | Aberto |
| 4 | Heurística de estruturação de dados (eixos, valores, legenda) é suficiente para todos os tipos de gráficos? | Médio — pode precisar de ajustes por tipo | Aberto |


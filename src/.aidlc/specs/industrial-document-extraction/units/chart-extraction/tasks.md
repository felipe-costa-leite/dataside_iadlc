# Implementation Tasks — chart-extraction
# Unit: chart-extraction
# Feature: industrial-document-extraction

## Summary

- **Total Tasks**: 6 tarefas em 3 fases, 3 execution waves
- **Strategy**: Layer-by-Layer — lógica pura (lib) antes dos consumidores (Lambdas)
- **Testing**: Test-after com mocks (pytest + moto)
- **Derived From**: 5 stories (US-08, US-09, US-10, US-11, US-12), 4 componentes, 2 entidades

## Overview

Lógica pura de detecção e extração de gráficos é criada primeiro (sem dependências AWS) para ser testável em isolamento. Os Lambdas que consomem essa lógica vêm depois. Testes fecham a unit.

**Checkbox Legend**:
- `[ ]` — Not started
- `[x]` — Completed
- `[!]` — Failed

---

- [ ] 1. Lógica de Gráficos (lib)
  - [ ] 1.1 Criar módulo `chart` com `chart_detector.py` e `chart_extractor.py`
    - **Deps**: None | **Ref**: `design.md` — Componentes lib
    - Criar `lib/idp_common_pkg/idp_common/chart/__init__.py` exportando as funções públicas
    - Criar `lib/idp_common_pkg/idp_common/chart/chart_detector.py`:
      - Dataclasses `Chart(chart_id, chart_type, confidence, bounding_box)` e `DetectionResult(charts, detection_count)`
      - Função `parse_rekognition_response(response: dict, min_confidence: float = 0.5) -> DetectionResult`
      - Lógica: filtrar detecções por confidence, gerar `chart_id` como `chart_{index:03d}`, extrair bounding_box
    - Criar `lib/idp_common_pkg/idp_common/chart/chart_extractor.py`:
      - Dataclass `ExtractionResult(axes, values, legend, confidence, needs_review, status)`
      - Função `extract_chart_data(textract_response: dict, chart_type: str, min_confidence: float = 0.7) -> ExtractionResult`
      - Heurística por tipo de gráfico:
        - `bar`: eixo X = categorias, eixo Y = valores numéricos
        - `line`: eixo X = tempo/categorias, eixo Y = valores, múltiplas séries
        - `pie`: valores percentuais, legenda com labels
        - `scatter`: eixo X e Y com valores numéricos
        - `table`: linhas e colunas estruturadas
      - Calcular confidence score: média de OCR confidence
      - Marcar `needs_review=True` se confidence < min_confidence

- [ ] 2. Lambdas de Orquestração
  - [ ] 2.1 Criar Lambda `chart_detector`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `chart_detector`
    - Criar `src/src/lambda/chart_detector/index.py`
    - Handler recebe evento Step Functions com `{doc_id, page_id, page_image_s3_uri, rekognition_model_arn}`
    - Chamar Rekognition `detect_custom_labels()` com modelo treinado
    - Chamar `parse_rekognition_response()` com `MIN_DETECTION_CONFIDENCE` das env vars
    - Para cada gráfico: estruturar com `chart_id`, `chart_type`, `confidence`, `bounding_box`
    - Gravar lista de gráficos em `s3://{working_bucket}/charts/{doc_id}/{page_id}/charts.json`
    - Retornar `{charts: [{chart_id, chart_type, confidence, bounding_box}], page_id, doc_id}`
    - Logging estruturado com AWS Lambda Powertools

  - [ ] 2.2 Criar Lambda `chart_extractor`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `chart_extractor`
    - Criar `src/src/lambda/chart_extractor/index.py`
    - Handler recebe evento Step Functions com `{doc_id, page_id, chart_id, chart_type, bounding_box, page_image_s3_uri}`
    - Extrair região do gráfico da imagem usando bounding_box (via PIL/Pillow)
    - Chamar Textract `detect_document_text()` na região extraída
    - Chamar `extract_chart_data()` com `chart_type` e `MIN_EXTRACTION_CONFIDENCE` das env vars
    - Gravar resultado em `s3://{working_bucket}/charts/{doc_id}/{page_id}/{chart_id}/data.json`
    - Retornar `{chart_id, status: success|needs_review, data, confidence}`
    - Logging estruturado com AWS Lambda Powertools

- [ ] 3. Testes Unitários
  - [ ] 3.1 Criar testes para `chart_detector.py` e `chart_extractor.py`
    - **Deps**: 1.1 | **Ref**: `design.md` — Implementation / Testes
    - Criar `lib/idp_common_pkg/tests/unit/chart/__init__.py`
    - Criar `lib/idp_common_pkg/tests/unit/chart/test_chart_detector.py`:
      - Teste: Rekognition response com 3 gráficos → 3 charts detectados
      - Teste: Gráficos com confidence < 0.5 são filtrados
      - Teste: `chart_id` gerado como `chart_0000`, `chart_0001`, etc.
      - Teste: Bounding box extraído corretamente
    - Criar `lib/idp_common_pkg/tests/unit/chart/test_chart_extractor.py`:
      - Teste: Textract response para gráfico de barras → eixos e valores estruturados
      - Teste: Gráfico com confidence < 0.7 → `needs_review=True`
      - Teste: Múltiplos tipos de gráficos (bar, line, pie, scatter)
      - Teste: Legenda extraída corretamente
    - Rodar `pytest tests/unit/chart/ -v` e confirmar 100% de aprovação

---

## Task Summary

| Task | Título | Dependências | Status |
|------|--------|--------------|--------|
| 1.1 | Módulo `chart` (chart_detector, chart_extractor) | None | [ ] |
| 2.1 | Lambda `chart_detector` | 1.1 | [ ] |
| 2.2 | Lambda `chart_extractor` | 1.1 | [ ] |
| 3.1 | Testes unitários do módulo `chart` | 1.1 | [ ] |

---

## Requirements Coverage

| Requisito | Implementado por | Status |
|-----------|-----------------|--------|
| US-08 — Detecção de gráficos | Task 2.1 (chart_detector Lambda) | [ ] |
| US-09 — Extração de dados de gráficos | Task 2.2 (chart_extractor Lambda) | [ ] |
| US-10 — Suporte a múltiplos tipos de gráficos | Task 1.1 (chart_extractor.py heurística) | [ ] |
| US-11 — Confiança de extração | Task 1.1 + Task 2.2 (confidence score) | [ ] |
| US-12 — Revisão manual de gráficos com baixa confiança | Task 2.2 (status=needs_review) | [ ] |

---

## Definition of Done

- [ ] `parse_rekognition_response()` filtra gráficos por confidence corretamente
- [ ] `extract_chart_data()` estrutura dados para múltiplos tipos de gráficos
- [ ] `chart_detector` Lambda grava metadados no S3
- [ ] `chart_extractor` Lambda extrai dados estruturados e marca para revisão se necessário
- [ ] Gráficos com confidence < 0.7 são marcados como `needs_review`
- [ ] Todos os testes unitários passam (`pytest tests/unit/chart/ -v`)

---

## Execution Waves

| Wave | Fases | Dependências Resolvidas |
|------|-------|------------------------|
| 1 | Fase 1 (lib) | Nenhuma |
| 2 | Fase 2 (Lambdas) | Wave 1 — 2.1 e 2.2 podem rodar em paralelo |
| 3 | Fase 3 (Testes) | Wave 1 |

### File Ownership Por Wave

**Wave 2** (paralelo):
- Task 2.1: `src/src/lambda/chart_detector/`
- Task 2.2: `src/src/lambda/chart_extractor/`

---

## Notes

**Technical Debt**: Modelo Rekognition Custom Labels precisa estar treinado antes da implementação — fora do escopo desta unit, documentado como Open Question #1 no design.

**Future Enhancements**:
- Suporte a OCR customizado para gráficos complexos
- Retry automático com modelo alternativo se confidence < threshold
- Integração com serviço de revisão manual (human-in-the-loop)


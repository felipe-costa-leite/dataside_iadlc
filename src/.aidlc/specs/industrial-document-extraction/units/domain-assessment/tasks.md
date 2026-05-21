# Implementation Tasks — domain-assessment
# Unit: domain-assessment
# Feature: industrial-document-extraction

## Summary

- **Total Tasks**: 6 tarefas em 3 fases, 3 execution waves
- **Strategy**: Layer-by-Layer — lógica pura (lib) antes dos consumidores (Lambdas)
- **Testing**: Test-after com mocks (pytest + moto)
- **Derived From**: 4 stories (US-17, US-18, US-19, US-20), 3 componentes, 2 entidades

## Overview

Lógica pura de classificação e avaliação de domínio é criada primeiro (sem dependências AWS) para ser testável em isolamento. Os Lambdas que consomem essa lógica vêm depois. Testes fecham a unit.

**Checkbox Legend**:
- `[ ]` — Not started
- `[x]` — Completed
- `[!]` — Failed

---

- [ ] 1. Lógica de Domínio (lib)
  - [ ] 1.1 Criar módulo `domain` com `domain_classifier.py` e `domain_assessor.py`
    - **Deps**: None | **Ref**: `design.md` — Componentes lib
    - Criar `lib/idp_common_pkg/idp_common/domain/__init__.py` exportando as funções públicas
    - Criar `lib/idp_common_pkg/idp_common/domain/domain_classifier.py`:
      - Dataclasses `ClassificationResult(domain_category, machine_type, failure_mode, severity, confidence, needs_review, status)`
      - Função `parse_bedrock_response(response: dict, min_confidence: float = 0.6) -> ClassificationResult`
      - Lógica: extrair campos estruturados da resposta do modelo, validar contra categorias conhecidas, calcular confidence
      - Categorias conhecidas: `machine-manual`, `stoppage-report`, `maintenance-log`, `other`
      - Severidades: `critical`, `high`, `medium`, `low`
    - Criar `lib/idp_common_pkg/idp_common/domain/domain_assessor.py`:
      - Dataclass `AssessmentResult(domain_category, machine_type, failure_mode, severity, confidence, assessment_notes, needs_review)`
      - Função `assess_domain(classification: ClassificationResult, document_metadata: dict) -> AssessmentResult`
      - Aplicar regras de negócio baseadas em domínio
      - Gerar notas de avaliação

- [ ] 2. Lambdas de Orquestração
  - [ ] 2.1 Criar Lambda `domain_classifier`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `domain_classifier`
    - Criar `src/src/lambda/domain_classifier/index.py`
    - Handler recebe evento Step Functions com `{doc_id, consolidated_text_s3_uri, chart_summary_s3_uri}`
    - Ler texto consolidado do S3
    - Ler sumário de gráficos do S3
    - Construir prompt para Bedrock Claude com contexto do documento
    - Chamar Bedrock `invoke_model()` com modelo Claude (env var `BEDROCK_MODEL_ID`)
    - Chamar `parse_bedrock_response()` com `MIN_CLASSIFICATION_CONFIDENCE` das env vars
    - Gravar resultado em `s3://{working_bucket}/domain/{doc_id}/assessment.json`
    - Retornar `{domain_category, machine_type, failure_mode, severity, confidence, needs_review}`
    - Logging estruturado com AWS Lambda Powertools

- [ ] 3. Testes Unitários
  - [ ] 3.1 Criar testes para `domain_classifier.py` e `domain_assessor.py`
    - **Deps**: 1.1 | **Ref**: `design.md` — Implementation / Testes
    - Criar `lib/idp_common_pkg/tests/unit/domain/__init__.py`
    - Criar `lib/idp_common_pkg/tests/unit/domain/test_domain_classifier.py`:
      - Teste: Bedrock response com classificação válida → resultado estruturado
      - Teste: Classificação com confidence < 0.6 → `needs_review=True`
      - Teste: Categorias conhecidas são validadas
      - Teste: Severidades são validadas
    - Criar `lib/idp_common_pkg/tests/unit/domain/test_domain_assessor.py`:
      - Teste: Classificação crítica → assessment com notas de severidade
      - Teste: Domínio desconhecido → `domain_category=other`
      - Teste: Regras de negócio aplicadas corretamente
    - Rodar `pytest tests/unit/domain/ -v` e confirmar 100% de aprovação

---

## Task Summary

| Task | Título | Dependências | Status |
|------|--------|--------------|--------|
| 1.1 | Módulo `domain` (domain_classifier, domain_assessor) | None | [ ] |
| 2.1 | Lambda `domain_classifier` | 1.1 | [ ] |
| 3.1 | Testes unitários do módulo `domain` | 1.1 | [ ] |

---

## Requirements Coverage

| Requisito | Implementado por | Status |
|-----------|-----------------|--------|
| US-17 — Classificação de domínio | Task 2.1 (domain_classifier Lambda) | [ ] |
| US-18 — Identificação de tipo de máquina | Task 1.1 (domain_classifier.py) | [ ] |
| US-19 — Detecção de modo de falha | Task 1.1 (domain_classifier.py) | [ ] |
| US-20 — Avaliação de severidade | Task 1.1 (domain_assessor.py) | [ ] |

---

## Definition of Done

- [ ] `parse_bedrock_response()` extrai campos estruturados corretamente
- [ ] `assess_domain()` aplica regras de negócio
- [ ] `domain_classifier` Lambda chama Bedrock e salva resultado em S3
- [ ] Classificações com confidence < 0.6 são marcadas como `needs_review`
- [ ] Categorias e severidades são validadas
- [ ] Todos os testes unitários passam (`pytest tests/unit/domain/ -v`)

---

## Execution Waves

| Wave | Fases | Dependências Resolvidas |
|------|-------|------------------------|
| 1 | Fase 1 (lib) | Nenhuma |
| 2 | Fase 2 (Lambdas) | Wave 1 — 2.1 pode rodar |
| 3 | Fase 3 (Testes) | Wave 1 |

### File Ownership Por Wave

**Wave 2**:
- Task 2.1: `src/src/lambda/domain_classifier/`

---

## Notes

**Technical Debt**: Bedrock Claude precisa estar disponível na conta AWS — fora do escopo desta unit, documentado como Open Question #1 no design.

**Future Enhancements**:
- Fine-tuning de modelo Claude para domínios específicos
- Integração com knowledge base de máquinas (ex: catálogo de tipos de máquinas)
- Retry automático com modelo alternativo se confidence < threshold


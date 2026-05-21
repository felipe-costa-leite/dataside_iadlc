# Implementation Tasks — page-fan-out
# Unit: page-fan-out
# Feature: industrial-document-extraction

## Summary

- **Total Tasks**: 6 tarefas em 3 fases, 3 execution waves
- **Strategy**: Layer-by-Layer — lógica pura (lib) antes dos consumidores (Lambdas)
- **Testing**: Test-after com mocks (pytest + moto)
- **Derived From**: 5 stories (US-01, US-13, US-14, US-15, US-16), 5 componentes, 2 entidades

## Overview

Lógica pura de particionamento, consolidação e progresso é criada primeiro (sem dependências AWS) para ser testável em isolamento. Os Lambdas que consomem essa lógica vêm depois. Testes fecham a unit.

**Checkbox Legend**:
- `[ ]` — Not started
- `[x]` — Completed
- `[!]` — Failed

---

- [ ] 1. Lógica de Batch (lib)
  - [ ] 1.1 Criar módulo `batch` com `partitioner.py`, `consolidator.py`, `progress_tracker.py`
    - **Deps**: None | **Ref**: `design.md` — Componentes lib
    - Criar `lib/idp_common_pkg/idp_common/batch/__init__.py` exportando as funções públicas
    - Criar `lib/idp_common_pkg/idp_common/batch/partitioner.py`:
      - Dataclasses `Batch(batch_id, page_ids)` e `SkippedPage(page_id, reason, char_count)` e `PartitionResult(batches, skipped_pages)`
      - Função `partition_pages(page_texts: dict[str, str], batch_size: int = 50, min_chars: int = 100) -> PartitionResult`
      - Lógica: filtrar páginas com `len(text.strip()) < min_chars`, dividir restantes em chunks de `batch_size`, gerar `batch_id` como `batch_{index:04d}`
    - Criar `lib/idp_common_pkg/idp_common/batch/consolidator.py`:
      - Dataclass `ConsolidatedResult(errors, records, pages_processed, pages_failed, pages_skipped, failed_pages, total_errors_extracted)`
      - Função `consolidate_results(batch_results: list[dict]) -> ConsolidatedResult`
      - Agregar campo `errors` (manuais) ou `records` (relatórios) de todos os batches
      - Acumular contadores e lista de `failed_pages`
    - Criar `lib/idp_common_pkg/idp_common/batch/progress_tracker.py`:
      - Função `initialize_progress(doc_id, pages_total, pages_skipped, table_name, dynamodb_resource=None)`
      - Função `update_batch_progress(doc_id, batch_id, pages_in_batch, failed_pages, table_name, dynamodb_resource=None)`
      - Função `finalize_progress(doc_id, processing_start_time, table_name, dynamodb_resource=None)`
      - Estimativa de conclusão: `estimated_completion = now + timedelta(seconds=pages_remaining / throughput)`
      - Usar `boto3.resource('dynamodb')` com injeção opcional para testabilidade

- [ ] 2. Lambdas de Orquestração
  - [ ] 2.1 Criar Lambda `document_partitioner`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `document_partitioner`
    - Criar `src/src/lambda/document_partitioner/index.py`
    - Handler recebe evento Step Functions com `{doc_id, doc_class, page_texts_s3_prefix, working_bucket, tracking_table}`
    - Ler textos OCR das páginas do S3 (usando `idp_common.s3.get_text_content`)
    - Chamar `partition_pages()` com `BATCH_SIZE` e `MIN_PAGE_CHARS` das env vars
    - Para cada batch: serializar `BatchManifest` e gravar em `s3://{working_bucket}/batches/{doc_id}/{batch_id}/manifest.json`
    - Chamar `initialize_progress()` com `pages_total` e `pages_skipped`
    - Retornar `{batches: [{batch_s3_uri, batch_id, page_range, doc_id, doc_class, max_concurrency}], doc_id}`
    - `max_concurrency` lido do config YAML da classe via `idp_common.config` (campo `max_concurrent_pages`, default: 10)
    - Logging estruturado com AWS Lambda Powertools

  - [ ] 2.2 Criar Lambda `batch_consolidator`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `batch_consolidator`
    - Criar `src/src/lambda/batch_consolidator/index.py`
    - Handler recebe evento Step Functions com `{doc_id, working_bucket, tracking_table, processing_start_time}`
    - Listar todos os objetos `batches/{doc_id}/*/result.json` no S3 via `s3.list_objects_v2` com paginação
    - Ler cada `result.json` e acumular em lista de `batch_results`
    - Chamar `consolidate_results()` para agregar
    - Gravar resultado final em `s3://{working_bucket}/results/{doc_id}/result.json`
    - Chamar `finalize_progress()` para atualizar DynamoDB
    - Retornar `{result_s3_uri, summary: {total_errors_extracted, pages_processed, pages_failed, pages_skipped, processing_time_seconds}}`

- [ ] 3. Testes Unitários
  - [ ] 3.1 Criar testes para `partitioner.py`, `consolidator.py` e `progress_tracker.py`
    - **Deps**: 1.1 | **Ref**: `design.md` — Implementation / Testes
    - Criar `lib/idp_common_pkg/tests/unit/batch/__init__.py`
    - Criar `lib/idp_common_pkg/tests/unit/batch/test_partitioner.py`:
      - Teste: documento com 150 páginas → 3 batches de 50
      - Teste: documento com 3.000 páginas → 60 batches de 50
      - Teste: páginas com < 100 chars são puladas e registradas em `skipped_pages`
      - Teste: último batch pode ter menos de 50 páginas
      - Teste: `batch_id` gerado como `batch_0000`, `batch_0001`, etc.
    - Criar `lib/idp_common_pkg/tests/unit/batch/test_consolidator.py`:
      - Teste: 3 batch_results com arrays `errors` → resultado consolidado com todos os erros
      - Teste: batch com `status=failed` → contabilizado em `pages_failed`
      - Teste: `total_errors_extracted` = soma de todos os erros de todos os batches
    - Criar `lib/idp_common_pkg/tests/unit/batch/test_progress_tracker.py` (com moto):
      - Teste: `initialize_progress` cria item no DynamoDB com campos corretos
      - Teste: `update_batch_progress` incrementa `pages_completed` atomicamente
      - Teste: `finalize_progress` zera `estimated_completion` e grava `processing_time_seconds`
    - Rodar `pytest tests/unit/batch/ -v` e confirmar 100% de aprovação

---

## Task Summary

| Task | Título | Dependências | Status |
|------|--------|--------------|--------|
| 1.1 | Módulo `batch` (partitioner, consolidator, progress_tracker) | None | [ ] |
| 2.1 | Lambda `document_partitioner` | 1.1 | [ ] |
| 2.2 | Lambda `batch_consolidator` | 1.1 | [ ] |
| 3.1 | Testes unitários do módulo `batch` | 1.1 | [ ] |

---

## Requirements Coverage

| Requisito | Implementado por | Status |
|-----------|-----------------|--------|
| US-01 — Processamento paralelo de páginas | Task 2.1 (partitioner → Map state input) | [ ] |
| US-13 — Particionamento de documentos longos | Task 1.1 (`partitioner.py`) + Task 2.1 | [ ] |
| US-14 — Controle de concorrência por tipo | Task 2.1 (lê `max_concurrent_pages` do config) | [ ] |
| US-15 — Monitoramento de progresso | Task 1.1 (`progress_tracker.py`) + Tasks 2.1/2.2 | [ ] |
| US-16 — Filtragem de páginas vazias | Task 1.1 (`partitioner.py` heurística) | [ ] |

---

## Definition of Done

- [ ] `partition_pages()` divide 3.000 páginas em 60 batches de 50 corretamente
- [ ] Páginas com < 100 chars são puladas e registradas
- [ ] `document_partitioner` Lambda grava manifests no S3 e inicializa DynamoDB
- [ ] `batch_consolidator` Lambda agrega todos os resultados parciais corretamente
- [ ] `progress_tracker` atualiza DynamoDB atomicamente a cada batch
- [ ] Todos os testes unitários passam (`pytest tests/unit/batch/ -v`)

---

## Execution Waves

| Wave | Fases | Dependências Resolvidas |
|------|-------|------------------------|
| 1 | Fase 1 (lib) | Nenhuma |
| 2 | Fase 2 (Lambdas) | Wave 1 — 2.1 e 2.2 podem rodar em paralelo |
| 3 | Fase 3 (Testes) | Wave 1 |

### File Ownership Por Wave

**Wave 2** (paralelo):
- Task 2.1: `src/src/lambda/document_partitioner/`
- Task 2.2: `src/src/lambda/batch_consolidator/`

---

## Notes

**Technical Debt**: A extensão do Step Functions (Map state) requer alteração na definição CDK — fora do escopo desta unit, documentado como Open Question #1 no design.

**Future Enhancements**:
- Retry automático de batches falhos sem reiniciar o documento inteiro
- `max_concurrent_pages` dinâmico baseado em quotas Bedrock disponíveis (Open Question #3)

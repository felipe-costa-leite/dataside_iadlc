# Design: page-fan-out
# Unit: page-fan-out
# Feature: industrial-document-extraction

## Summary

- **Architecture**: Serverless Event-Driven — Lambda + Step Functions Map state + S3 como intermediário de payload
- **Stack**: Python 3.12 / AWS Lambda / Step Functions / S3 / DynamoDB
- **Componentes**: 5 — `document_partitioner` Lambda, `batch_consolidator` Lambda, `partitioner.py`, `consolidator.py`, `progress_tracker.py`
- **Entidades**: 2 — `BatchManifest`, `BatchResult`
- **Endpoints**: Nenhum — acionado pelo Step Functions existente
- **Integrações**: Step Functions Map state (extensão), S3 (intermediário), DynamoDB (progresso)
- **Testes**: Unitários com mocks (pytest + moto)
- **Decisões-chave**: 50p/batch fixo, S3 como intermediário, `max_concurrent_pages` por classe no config YAML, checkpoint por batch, heurística de páginas vazias (100 chars)

---

## Architecture

**Padrão**: Fan-out/Fan-in via Step Functions Map state. O `document_partitioner` divide o documento em batches e grava metadados no S3. O Map state dispara extração paralela por batch. O `batch_consolidator` agrega os resultados.

```
S3 Upload (PDF >100 páginas)
        │
        ▼
Step Functions (existente)
        │
        ├── OCR Lambda (existente) — gera texto por página
        │
        ├── [NOVO] document_partitioner Lambda
        │       ├── Lê total de páginas do documento
        │       ├── Filtra páginas vazias (< MIN_PAGE_CHARS chars)
        │       ├── Divide em batches de BATCH_SIZE páginas
        │       ├── Grava manifest de cada batch em S3:
        │       │     s3://{bucket}/batches/{doc_id}/{batch_id}/manifest.json
        │       ├── Registra pages_total no DynamoDB
        │       └── Retorna lista de {batch_s3_uri, batch_id, page_range}
        │
        ├── [NOVO] Step Functions Map state (fan-out)
        │       MaxConcurrency: lido de max_concurrent_pages no config YAML
        │       Input: cada item da lista de batches
        │       │
        │       └── Extraction Lambda (existente, por batch)
        │               ├── Lê manifest do S3
        │               ├── Processa páginas do batch
        │               ├── Grava resultado parcial:
        │               │     s3://{bucket}/batches/{doc_id}/{batch_id}/result.json
        │               └── Atualiza pages_completed no DynamoDB
        │
        └── [NOVO] batch_consolidator Lambda
                ├── Lista todos os batches/{doc_id}/*/result.json no S3
                ├── Agrega arrays de erros de todos os batches
                ├── Gera sumário {total_errors_extracted, pages_processed,
                │     pages_failed, pages_skipped, processing_time_seconds}
                └── Grava resultado final:
                      s3://{bucket}/results/{doc_id}/result.json
```

---

## Componentes

### `src/src/lambda/document_partitioner/index.py`

- **Propósito**: Recebe um documento com >100 páginas, divide em batches de 50 páginas, filtra páginas vazias, grava manifests no S3 e inicializa o progresso no DynamoDB.
- **Tecnologia**: Python 3.12, boto3, AWS Lambda Powertools (structured logging)
- **Responsabilidades**:
  - Ler `BATCH_SIZE` (env var, default: 50) e `MIN_PAGE_CHARS` (env var, default: 100)
  - Ler `max_concurrent_pages` do config YAML da classe do documento
  - Filtrar páginas com texto < `MIN_PAGE_CHARS` chars (registrar como `skipped`)
  - Dividir páginas restantes em batches de `BATCH_SIZE`
  - Para cada batch: gravar `manifest.json` em `s3://{bucket}/batches/{doc_id}/{batch_id}/manifest.json`
  - Gravar `pages_total`, `pages_skipped`, `pages_completed=0`, `pages_failed=0` no DynamoDB
  - Retornar lista de `{batch_s3_uri, batch_id, page_range, doc_id, doc_class}` para o Map state
- **Expõe**: Lista de batch descriptors para o Step Functions Map state
- **Consome**: S3 (texto OCR por página), DynamoDB (registro do documento), config YAML (max_concurrent_pages)

---

### `src/src/lambda/batch_consolidator/index.py`

- **Propósito**: Após o Map state completar, agrega todos os resultados parciais de batches em um único artefato final no S3.
- **Tecnologia**: Python 3.12, boto3
- **Responsabilidades**:
  - Listar todos os objetos em `s3://{bucket}/batches/{doc_id}/*/result.json`
  - Para cada result.json: ler e acumular array `errors` (para manuais) ou registros (para relatórios)
  - Acumular contadores: `pages_processed`, `pages_failed`, `pages_skipped`
  - Calcular `processing_time_seconds` (timestamp final - timestamp inicial do DynamoDB)
  - Gravar resultado consolidado em `s3://{bucket}/results/{doc_id}/result.json`
  - Atualizar status final no DynamoDB: `pages_completed`, `estimated_completion=null`
- **Expõe**: Artefato consolidado em S3 consumido pelo pipeline downstream
- **Consome**: S3 (resultados parciais por batch), DynamoDB (timestamps)

---

### `lib/idp_common_pkg/idp_common/batch/partitioner.py`

- **Propósito**: Lógica pura de particionamento — sem dependências AWS. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `partition_pages(page_texts: dict[str, str], batch_size: int, min_chars: int) -> PartitionResult`
  - Retornar `PartitionResult(batches: list[Batch], skipped_pages: list[SkippedPage])`
  - Cada `Batch`: `{batch_id: str, page_ids: list[str]}`
  - Cada `SkippedPage`: `{page_id: str, reason: str, char_count: int}`
- **Expõe**: `partition_pages()`, `PartitionResult`, `Batch`, `SkippedPage`
- **Consome**: Nada

---

### `lib/idp_common_pkg/idp_common/batch/consolidator.py`

- **Propósito**: Lógica pura de consolidação de resultados parciais. Testável em isolamento.
- **Tecnologia**: Python 3.12
- **Responsabilidades**:
  - `consolidate_results(batch_results: list[dict]) -> ConsolidatedResult`
  - Agregar arrays `errors` de todos os batches em lista única
  - Calcular sumário: `total_errors_extracted`, `pages_processed`, `pages_failed`, `pages_skipped`
  - Preservar metadados de falha por página: `{page_id, error_type, error_message}`
- **Expõe**: `consolidate_results()`, `ConsolidatedResult`
- **Consome**: Nada

---

### `lib/idp_common_pkg/idp_common/batch/progress_tracker.py`

- **Propósito**: Atualiza o progresso de processamento no DynamoDB a cada batch concluído.
- **Tecnologia**: Python 3.12, boto3
- **Responsabilidades**:
  - `initialize_progress(doc_id, pages_total, pages_skipped, table_name)` — cria registro inicial
  - `update_batch_progress(doc_id, batch_id, pages_in_batch, failed_pages, table_name)` — incrementa `pages_completed`/`pages_failed`, recalcula `estimated_completion`
  - `finalize_progress(doc_id, table_name)` — marca `estimated_completion=null`, grava `processing_time_seconds`
  - Estimativa de conclusão: `estimated_completion = now + (pages_remaining / throughput_pages_per_sec)`
- **Expõe**: `initialize_progress()`, `update_batch_progress()`, `finalize_progress()`
- **Consome**: DynamoDB

---

## Data Model

### `BatchManifest` (S3: `batches/{doc_id}/{batch_id}/manifest.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `doc_id` | string | ID do documento |
| `batch_id` | string | ID único do batch (ex: `batch_0001`) |
| `doc_class` | string | Classe do documento (`industrial-error-manual`, etc.) |
| `page_ids` | list[string] | IDs das páginas neste batch |
| `page_s3_uris` | list[string] | URIs S3 do texto OCR de cada página |
| `batch_index` | integer | Índice sequencial do batch (0-based) |
| `total_batches` | integer | Total de batches do documento |

---

### `BatchResult` (S3: `batches/{doc_id}/{batch_id}/result.json`)

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `doc_id` | string | ID do documento |
| `batch_id` | string | ID do batch |
| `status` | string | `success` \| `partial` \| `failed` |
| `errors` | list[object] | Array de `ErrorCatalogEntry` extraídos (para manuais) |
| `records` | list[object] | Array de `StoppageReport` extraídos (para relatórios) |
| `pages_processed` | integer | Páginas processadas com sucesso neste batch |
| `pages_failed` | integer | Páginas que falharam neste batch |
| `failed_pages` | list[object] | `[{page_id, error_type, error_message}]` |
| `processing_time_seconds` | float | Tempo de processamento do batch |

---

### DynamoDB — campos adicionados ao registro do documento

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `pages_total` | integer | Total de páginas do documento (excluindo skipped) |
| `pages_skipped` | integer | Páginas puladas por heurística de conteúdo vazio |
| `pages_completed` | integer | Páginas processadas com sucesso até agora |
| `pages_failed` | integer | Páginas que falharam até agora |
| `estimated_completion` | string (ISO 8601) | Estimativa de conclusão (null após finalização) |
| `processing_start_time` | string (ISO 8601) | Timestamp de início do particionamento |

---

## Implementation

### Estrutura de Diretórios

```
src/src/lambda/
├── document_partitioner/
│   └── index.py                          ← NOVO
└── batch_consolidator/
    └── index.py                          ← NOVO

lib/idp_common_pkg/idp_common/
└── batch/
    ├── __init__.py                       ← NOVO
    ├── partitioner.py                    ← NOVO
    ├── consolidator.py                   ← NOVO
    └── progress_tracker.py              ← NOVO

lib/idp_common_pkg/tests/unit/
└── batch/
    ├── __init__.py                       ← NOVO
    ├── test_partitioner.py               ← NOVO
    ├── test_consolidator.py              ← NOVO
    └── test_progress_tracker.py         ← NOVO
```

### Variáveis de Ambiente (document_partitioner)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `BATCH_SIZE` | `50` | Páginas por batch |
| `MIN_PAGE_CHARS` | `100` | Mínimo de chars para não pular página |
| `WORKING_BUCKET` | — | Bucket S3 para batches e resultados |
| `TRACKING_TABLE` | — | Tabela DynamoDB de rastreamento |
| `LOG_LEVEL` | `INFO` | Nível de log |

### Convenções

- **Arquivos Lambda**: `index.py` (padrão do projeto)
- **Módulos lib**: snake_case, docstrings Google style
- **S3 paths**: `batches/{doc_id}/{batch_id}/manifest.json` e `result.json`
- **Testes**: pytest + moto para mock de S3 e DynamoDB; sem chamadas reais AWS no CI

---

## Non-Functional Requirements

- **Throughput**: 3.000 páginas em <4h com `MaxConcurrency=20` e `BATCH_SIZE=50` → 60 batches × ~3min/batch = ~9min total (bem abaixo do limite)
- **Throughput relatório**: 250 páginas em <30min com `MaxConcurrency=20` → 5 batches × ~3min = ~15min
- **Isolamento de falhas**: falha em uma página não interrompe o batch; falha em um batch não interrompe o documento
- **Idempotência**: re-execução de um batch sobrescreve o `result.json` existente sem duplicar dados
- **Compatibilidade**: zero breaking changes — documentos com ≤100 páginas continuam no fluxo existente sem passar pelo particionador

---

## Traceability

| Requisito | Componente | Arquivo |
|-----------|-----------|---------|
| US-01 — Processamento paralelo de páginas | Map state + `document_partitioner` | `src/lambda/document_partitioner/index.py` |
| US-13 — Particionamento de documentos longos | `partitioner.py` + `document_partitioner` | `batch/partitioner.py` |
| US-14 — Controle de concorrência por tipo | `document_partitioner` (lê config YAML) | `src/lambda/document_partitioner/index.py` |
| US-15 — Monitoramento de progresso | `progress_tracker.py` | `batch/progress_tracker.py` |
| US-16 — Filtragem de páginas vazias | `partitioner.py` (heurística MIN_PAGE_CHARS) | `batch/partitioner.py` |

---

## Open Questions & Risks

| # | Questão/Risco | Impacto | Status |
|---|--------------|---------|--------|
| 1 | O Step Functions existente suporta extensão com Map state sem refatoração do CDK? Verificar definição atual. | Alto — pode exigir mudança na definição do state machine | Aberto |
| 2 | `max_concurrent_pages` no config YAML — o `ExtractionService` já lê campos customizados além dos padrões? | Médio — pode precisar de extensão no `IDPConfig` | Aberto |
| 3 | Limite de concorrência Lambda da conta AWS pode ser atingido com 20 batches paralelos × múltiplos documentos simultâneos | Alto — verificar service quotas antes de deploy em produção | Aberto |

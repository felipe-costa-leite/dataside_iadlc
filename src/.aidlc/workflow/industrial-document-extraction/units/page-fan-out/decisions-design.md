# Decision Gate D3 — Design
# Unit: page-fan-out
# Feature: industrial-document-extraction

## Context Summary

- **Unit**: `page-fan-out` — camada de orquestração para particionamento de documentos longos
- **Stories**: US-01, US-13, US-14, US-15, US-16 (5 stories)
- **Stack existente**: Python 3.12, AWS Lambda, Step Functions, S3, DynamoDB
- **Dependência**: `industrial-config` (Data) — apenas para testes de integração com documentos reais
- **Threshold de particionamento**: documentos com >100 páginas
- **Targets**: 250p em <30 min, 3.000p em <4 horas

---

## Decisions

### D3-01 — Tamanho do Batch de Páginas

Answer:
1 — 50 páginas/batch (configurável via `BATCH_SIZE`). Para 3.000 páginas = 60 batches. Com MaxConcurrency=20, processa em ~3 waves. Cada batch de 50p bem dentro do timeout de 15min.

### D3-02 — Estratégia de Particionamento

Answer:
1 — Particionamento fixo. Simples, previsível, fácil de testar. Tamanho configurável via env var `BATCH_SIZE` (default: 50).

### D3-03 — Intermediário de Payload

Answer:
1 — S3 apenas. Elimina risco de estouro de payload 256KB. Step Functions passa apenas `{batch_s3_uri, doc_id, batch_id, page_range}`.

### D3-04 — Controle de Concorrência

Answer:
2 — `max_concurrent_pages` por classe no config YAML. Lido pelo Lambda particionador ao montar o input do Map state. Default: 10 para manuais, 20 para relatórios.

### D3-05 — Checkpoint e Resume

Answer:
2 — Checkpoint por batch. Cada batch grava resultado em `s3://{bucket}/batches/{doc_id}/{batch_id}/result.json` antes de retornar. Falhas isoladas por batch.

### D3-06 — Detecção de Páginas Vazias

Answer:
1 — Heurística simples. Threshold configurável via `MIN_PAGE_CHARS` (default: 100). Páginas puladas registradas com `{page_number, skipped: true, reason: "below_min_chars"}`.

### D3-07 — Consolidação de Resultados

Answer:
1 — Lambda consolidador dedicado. Lê todos os `batches/{doc_id}/*/result.json` do S3, agrega em um único JSON, grava em `results/{doc_id}/result.json`. Inclui sumário de processamento.

### D3-08 — Monitoramento de Progresso

Answer:
1 — DynamoDB apenas. Cada batch atualiza `{pages_total, pages_completed, pages_failed, estimated_completion}` no registro do documento. Alinhado com padrão existente do `workflow_tracker`.

---

## Decisions Summary

| ID | Decisão | Resposta |
|---|---|---|
| D3-01 | Tamanho do batch | 50 páginas/batch (configurável via `BATCH_SIZE`) |
| D3-02 | Estratégia de particionamento | Fixo — número fixo de páginas, último batch menor |
| D3-03 | Intermediário de payload | S3 apenas — Step Functions passa apenas S3 URIs |
| D3-04 | Controle de concorrência | `max_concurrent_pages` por classe no config YAML |
| D3-05 | Checkpoint e resume | Checkpoint por batch — resultado parcial em S3 antes de retornar |
| D3-06 | Detecção de páginas vazias | Heurística simples — `MIN_PAGE_CHARS=100`, configurável |
| D3-07 | Consolidação de resultados | Lambda consolidador dedicado — agrega JSONs parciais do S3 |
| D3-08 | Monitoramento de progresso | DynamoDB apenas — `pages_total/completed/failed/estimated_completion` |

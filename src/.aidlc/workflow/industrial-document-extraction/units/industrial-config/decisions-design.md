# Decision Gate D3 — Design
# Unit: industrial-config
# Feature: industrial-document-extraction

## Context Summary

- **Unit**: `industrial-config` — camada de configuração para classes de documento industrial
- **Stories**: US-02, US-03, US-04, US-05, US-06, US-07 (6 stories)
- **Stack existente**: Python 3.12, config YAML + JSON Schema, Pydantic, Bedrock (Claude)
- **Padrão de referência**: `config_library/unified/bank-statement-sample/config.yaml`
- **Convenções Brownfield**: config YAML com JSON Schema inline, `x-aws-idp-*` extensions, Pydantic gerado dinamicamente

---

## Decisions

### D3-01 — Modelo Bedrock para Extração Industrial

Qual modelo Bedrock usar como padrão para as classes industriais?

**Contexto**: O projeto suporta override de modelo por classe via `model_id` no config. Documentos industriais têm terminologia técnica densa e tabelas estruturadas — modelos mais capazes tendem a preservar melhor os termos exatos.

**Opções**:
1. `anthropic.claude-3-5-sonnet-20241022-v2:0` — melhor acurácia, custo maior (~$3/1M input tokens)
2. `anthropic.claude-3-5-haiku-20241022-v1:0` — boa acurácia, custo menor (~$0.80/1M input tokens)
3. `anthropic.claude-3-7-sonnet-20250219-v1:0` — máxima acurácia, custo mais alto
4. Sem override — usar modelo padrão do sistema

Answer:
usar o nova2lite
---

### D3-02 — Estrutura do Schema para Catálogo de Erros

Como modelar o schema JSON Schema para o catálogo de erros?

**Contexto**: Cada página do manual contém múltiplos erros. O schema precisa capturar a lista de erros por página com os campos: `component`, `error_number`, `error_class`, `error_text`, `cause`, `action`.

**Opções**:
1. Array plano no root: `{ "errors": [{ component, error_number, ... }] }` — simples, sem metadados de página
2. Com metadados de página: `{ "page_errors": [{ component, error_number, ... }] }` — sem agrupar por página (cada invocação já é uma página)
3. Com campo de página explícito: `{ "page_number": int, "errors": [...] }` — útil para rastreabilidade no resultado consolidado

Answer:
1
---

### D3-03 — Campos Obrigatórios vs. Opcionais no Schema de Erros

Quais campos do catálogo de erros são obrigatórios?

**Contexto**: Alguns campos podem estar ausentes em certas páginas (ex: `action` pode não estar presente para todos os erros). O schema JSON Schema controla quais campos são `required`.

**Opções**:
1. Apenas `error_number` e `error_text` obrigatórios — demais opcionais
2. `error_number`, `error_class` e `error_text` obrigatórios — demais opcionais
3. Todos os 6 campos obrigatórios (`component`, `error_number`, `error_class`, `error_text`, `cause`, `action`)
4. Nenhum obrigatório — todos opcionais (máxima flexibilidade)

Answer:
3
---

### D3-04 — Método de Avaliação para Campos Técnicos

Qual `x-aws-idp-evaluation-method` usar para campos com terminologia técnica industrial?

**Contexto**: O sistema suporta `EXACT`, `FUZZY`, `SEMANTIC`, `NUMERIC_EXACT`. Para códigos de erro (ex: "F001", "ALM-23"), `EXACT` é o mais adequado. Para textos descritivos, `SEMANTIC` ou `FUZZY`.

**Opções**:
1. `error_number` → EXACT; `error_class` → EXACT; `component` → FUZZY; `error_text` → SEMANTIC; `cause` → SEMANTIC; `action` → SEMANTIC
2. Todos os campos → FUZZY (mais tolerante a variações de OCR)
3. Campos de código → EXACT; campos de texto → FUZZY
4. Sem evaluation method (omitir `x-aws-idp-evaluation-method`)

Answer:
2
---

### D3-05 — Confidence Threshold por Campo

Qual threshold de confiança usar para os campos industriais?

**Contexto**: O sistema usa `x-aws-idp-confidence-threshold` por campo. Acurácia mínima exigida é 90%. Campos críticos como `error_number` devem ter threshold mais alto.

**Opções**:
1. Campos de código (`error_number`, `error_class`, `component`) → 0.95; campos de texto → 0.85
2. Todos os campos → 0.90 (uniforme, alinhado com requisito mínimo)
3. Campos de código → 0.99; campos de texto → 0.80
4. Sem threshold (omitir `x-aws-idp-confidence-threshold`)

Answer:
4
---

### D3-06 — Few-Shot Examples: Formato e Quantidade

Como estruturar os few-shot examples para as classes industriais?

**Contexto**: O sistema suporta few-shot examples no config YAML. Para documentos com terminologia técnica, exemplos concretos ajudam o LLM a preservar termos exatos.

**Opções**:
1. 2 exemplos por classe (1 caso típico + 1 caso com campos ausentes)
2. 3 exemplos por classe (1 típico + 1 com campos ausentes + 1 com terminologia ambígua)
3. 1 exemplo por classe (mínimo viável)
4. Sem few-shot (confiar no system prompt)

Answer:
4
---

### D3-07 — System Prompt: Estratégia de Instrução para Terminologia

Como instruir o LLM a preservar terminologia técnica industrial?

**Opções**:
1. Instrução explícita no system prompt: "Extract text EXACTLY as it appears. Never normalize, expand, or translate technical codes (e.g., 'F001', 'E-Stop', 'ALM-23'). Preserve manufacturer nomenclature verbatim."
2. Instrução + glossário inline de exemplos de termos a preservar
3. Instrução + regra negativa: "Do NOT expand abbreviations, do NOT translate error codes, do NOT normalize component names"
4. Combinação de 1 e 3 (instrução positiva + regra negativa)

Answer:
1
---

### D3-08 — Prompt Caching

Habilitar prompt caching para as classes industriais?

**Contexto**: O system prompt com vocabulário técnico industrial é estático e repetido em cada invocação de página. Prompt caching (Claude) pode reduzir 60–80% do custo em invocações repetidas.

**Opções**:
1. Sim — habilitar prompt caching no system prompt (recomendado para manuais com 3.000 páginas)
2. Não — desabilitar (simplicidade, sem overhead de cache management)
3. Condicional — habilitar apenas para `industrial-error-manual`, não para `industrial-stoppage-report`

Answer:
1
---

### D3-09 — Testes: Estratégia de Validação

Como validar que as classes industriais atingem acurácia ≥ 90%?

**Opções**:
1. Testes unitários com fixtures de páginas sintéticas (sem chamada real ao Bedrock)
2. Testes de integração com páginas reais de amostra (requer credenciais AWS)
3. Ambos: unitários com mocks + integração com amostras reais em ambiente de dev
4. Apenas validação manual (sem testes automatizados nesta unit)

Answer:
2
---

## Decisions Summary

| ID | Decisão | Resposta |
|---|---|---|
| D3-01 | Modelo Bedrock | `amazon.nova-2-lite-v1:0` — Amazon Nova 2 Lite (segunda geração, multimodal, 1M context window, prompt caching suportado) |
| D3-02 | Estrutura do schema de erros | Array plano no root: `{ "errors": [...] }` |
| D3-03 | Campos obrigatórios | Todos os 6 campos obrigatórios: `component`, `error_number`, `error_class`, `error_text`, `cause`, `action` |
| D3-04 | Evaluation method | Todos os campos → FUZZY |
| D3-05 | Confidence threshold | Omitir `x-aws-idp-confidence-threshold` |
| D3-06 | Few-shot examples | Sem few-shot — confiar no system prompt |
| D3-07 | System prompt strategy | Instrução explícita de preservação verbatim (opção 1) |
| D3-08 | Prompt caching | Habilitado para ambas as classes |
| D3-09 | Estratégia de testes | Testes de integração com amostras reais (requer credenciais AWS) |

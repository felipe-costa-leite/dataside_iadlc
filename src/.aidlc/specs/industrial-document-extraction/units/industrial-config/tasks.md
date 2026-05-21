# Implementation Tasks — industrial-config
# Unit: industrial-config
# Feature: industrial-document-extraction

## Summary

- **Total Tasks**: 5 tarefas em 3 fases, 2 execution waves
- **Strategy**: Component-First — base compartilhada (prompts) antes dos consumidores (configs)
- **Testing**: Test-after com integração real (pytest + credenciais AWS)
- **Derived From**: 6 stories (US-02, US-03, US-04, US-05, US-06, US-07), 3 componentes, 2 entidades

## Overview

Tarefas organizadas por componente lógico. `industrial_prompts.py` é criado primeiro pois é a base compartilhada. Os dois configs de classe são independentes entre si e podem ser desenvolvidos em paralelo após os prompts. Testes de integração fecham a unit.

**Checkbox Legend**:
- `[ ]` — Not started
- `[x]` — Completed
- `[!]` — Failed

**Derived From**:
- Requirements: 6 user stories de `requirements.md` (US-02 a US-07)
- Design: 3 componentes, 2 entidades de `units/industrial-config/design.md`

**Strategy**: Component-First
**Rationale**: `industrial_prompts.py` é dependência lógica dos dois configs (os system prompts são definidos lá e referenciados nos testes). Criar primeiro garante que os configs possam ser validados contra os prompts corretos.

---

- [x] 1. Base de Prompts Industriais
  - [x] 1.1 Criar `industrial_prompts.py` com constantes de system prompt
    - **Deps**: None | **Ref**: `design.md` — System Prompts
    - Criar `lib/idp_common_pkg/idp_common/extraction/industrial_prompts.py`
    - Exportar constante `INDUSTRIAL_ERROR_SYSTEM_PROMPT` com instrução de preservação verbatim + `<<CACHEPOINT>>`
    - Exportar constante `INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT` com instrução de correlação `operator_node` + `<<CACHEPOINT>>`
    - Adicionar docstring de módulo explicando propósito e uso
    - Verificar que `<<CACHEPOINT>>` está posicionado após as instruções estáticas e antes da instrução de extração (para maximizar tokens cacheados)

- [x] 2. Configuração das Classes de Documento
  - [x] 2.1 Criar config da classe `industrial-error-manual`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `industrial-error-manual/config.yaml` + Entidade `ErrorCatalogEntry`
    - Criar diretório `config_library/unified/industrial-error-manual/`
    - Criar `config.yaml` seguindo padrão de `bank-statement-sample/config.yaml`
    - Definir `use_bda: false`, `chat.enabled: true`
    - Definir `model_id: amazon.nova-2-lite-v1:0` como override de modelo
    - Definir system prompt com conteúdo de `INDUSTRIAL_ERROR_SYSTEM_PROMPT` (incluindo `<<CACHEPOINT>>`)
    - Definir schema JSON Schema Draft 2020-12 com `$id: industrial-error-manual` e `x-aws-idp-document-type: industrial-error-manual`
    - Schema root: objeto com propriedade `errors` do tipo array
    - Cada item do array: objeto com 6 campos obrigatórios (`component`, `error_number`, `error_class`, `error_text`, `cause`, `action`), todos `type: string`, todos com `x-aws-idp-evaluation-method: FUZZY`
    - Campos ausentes devem retornar `null` — garantir que o schema não use `additionalProperties: false` de forma restritiva
    - Validar config com `python config_library/test_config_library.py`

  - [x] 2.2 Criar config da classe `industrial-stoppage-report`
    - **Deps**: 1.1 | **Ref**: `design.md` — Componente `industrial-stoppage-report/config.yaml` + Entidade `StoppageReport`
    - Criar diretório `config_library/unified/industrial-stoppage-report/`
    - Criar `config.yaml` seguindo padrão de `bank-statement-sample/config.yaml`
    - Definir `use_bda: false`, `chat.enabled: true`
    - Definir `model_id: amazon.nova-2-lite-v1:0`
    - Definir system prompt com conteúdo de `INDUSTRIAL_STOPPAGE_SYSTEM_PROMPT` (incluindo `<<CACHEPOINT>>`)
    - Definir schema JSON Schema Draft 2020-12 com `$id: industrial-stoppage-report` e `x-aws-idp-document-type: industrial-stoppage-report`
    - Schema root: objeto com 8 campos obrigatórios: `come` (string, format: date-time), `gone` (string, format: date-time), `group_name` (string), `comment` (string), `priority` (string), `seconds` (integer), `operator_name` (string), `operator_node` (string)
    - Todos os campos com `x-aws-idp-evaluation-method: FUZZY`
    - Adicionar `description` em `operator_node` explicitando correlação com `component` do manual de erros
    - Validar config com `python config_library/test_config_library.py`

- [x] 3. Validação e Testes de Integração
  - [x] 3.1 Validar configs contra o pipeline GenAIIDP
    - **Deps**: 2.1, 2.2 | **Ref**: `design.md` — Implementation / Setup de Dev
    - Executar `python config_library/test_config_library.py` e confirmar que ambas as classes passam na validação
    - Verificar que `ExtractionService._get_class_schema("industrial-error-manual")` retorna o schema correto
    - Verificar que `ExtractionService._get_class_schema("industrial-stoppage-report")` retorna o schema correto
    - Confirmar que o Pydantic model gerado dinamicamente contém todos os campos esperados para cada classe

  - [x] 3.2 Criar testes de integração com amostras reais
    - **Deps**: 3.1 | **Ref**: `design.md` — Implementation / Testes
    - Criar `lib/idp_common_pkg/tests/unit/extraction/test_industrial_config.py`
    - Teste 1 — `industrial-error-manual`: submeter página de amostra de manual de erros ao pipeline com a nova classe; verificar que o resultado contém array `errors` com todos os 6 campos; verificar que `error_number` é preservado verbatim (ex: "F001" não vira "Fault 001")
    - Teste 2 — `industrial-stoppage-report`: submeter página de amostra de relatório de parada; verificar que o resultado contém todos os 8 campos; verificar que `operator_node` é preservado verbatim
    - Teste 3 — correlação: verificar que `operator_node` extraído do relatório corresponde ao `component` extraído do manual para o mesmo equipamento
    - Marcar testes com `@pytest.mark.integration` para separação de CI vs. dev
    - Documentar no arquivo como obter credenciais AWS e amostras de documentos para rodar os testes

---

## Task Summary

| Task | Título | Dependências | Status |
|------|--------|--------------|--------|
| 1.1 | Criar `industrial_prompts.py` | None | [ ] |
| 2.1 | Config `industrial-error-manual` | 1.1 | [ ] |
| 2.2 | Config `industrial-stoppage-report` | 1.1 | [ ] |
| 3.1 | Validar configs contra pipeline | 2.1, 2.2 | [ ] |
| 3.2 | Testes de integração com amostras reais | 3.1 | [ ] |

---

## Requirements Coverage

| Requisito | Implementado por | Status |
|-----------|-----------------|--------|
| US-02 — Extração estruturada de catálogo de erros | Task 2.1 (schema `errors[]` com 6 campos) | [ ] |
| US-03 — Preservação de terminologia técnica | Task 1.1 (system prompt verbatim), Task 3.2 (teste de preservação) | [ ] |
| US-04 — Configuração de classe `industrial-error-manual` | Task 2.1 | [ ] |
| US-05 — Extração de campos de relatório de parada | Task 2.2 (schema com 8 campos) | [ ] |
| US-06 — Correlação entre relatório e manual | Task 2.2 (`operator_node` verbatim), Task 3.2 (teste de correlação) | [ ] |
| US-07 — Configuração de classe `industrial-stoppage-report` | Task 2.2 | [ ] |

---

## Design Coverage

**Componentes**: 3 componentes → Tasks 1.1, 2.1, 2.2
**Entidades**: 2 entidades → Tasks 2.1 (`ErrorCatalogEntry`), 2.2 (`StoppageReport`)
**Endpoints**: Nenhum
**Integrações**: Pipeline GenAIIDP → Tasks 3.1, 3.2

---

## Definition of Done

- [ ] `industrial_prompts.py` criado com as duas constantes de system prompt e `<<CACHEPOINT>>` posicionado corretamente
- [ ] `config_library/unified/industrial-error-manual/config.yaml` criado e validado pelo `test_config_library.py`
- [ ] `config_library/unified/industrial-stoppage-report/config.yaml` criado e validado pelo `test_config_library.py`
- [ ] `ExtractionService` carrega ambas as classes sem erros
- [ ] Testes de integração passam com amostras reais (acurácia ≥ 90% nos campos testados)
- [ ] `error_number` e `operator_node` preservados verbatim nos testes

---

## Execution Waves

| Wave | Fases | Dependências Resolvidas |
|------|-------|------------------------|
| 1 | Fase 1 (Prompts) | Nenhuma — ponto de partida |
| 2 | Fase 2 (Configs) | Wave 1 — 2.1 e 2.2 podem rodar em paralelo |
| 3 | Fase 3 (Validação + Testes) | Wave 2 |

### File Ownership Por Wave

**Wave 2** (paralelo):
- Task 2.1: `config_library/unified/industrial-error-manual/`
- Task 2.2: `config_library/unified/industrial-stoppage-report/`

**Wave 3** (sequencial):
- Task 3.1: leitura de configs existentes (sem escrita)
- Task 3.2: `lib/idp_common_pkg/tests/unit/extraction/test_industrial_config.py`

---

## Notes

**Technical Debt**: Os system prompts estão duplicados entre `industrial_prompts.py` e os `config.yaml` (o YAML precisa do texto inline). Considerar em iteração futura um mecanismo de referência de prompt no config YAML para evitar duplicação.

**Future Enhancements**:
- Few-shot examples com imagens reais de páginas de manual (US-03 — melhoria de acurácia)
- Schema de `come`/`gone` com validação de formato após confirmar padrão dos documentos reais (Open Question #2)
- Regras de correlação `operator_node` ↔ `component` após validação com amostras reais (Open Question #3)

# Decision Gate D4 — Tasks
# Unit: industrial-config
# Feature: industrial-document-extraction

## Context Summary

- **Unit**: `industrial-config` — camada de configuração para classes de documento industrial
- **Design aprovado**: 3 arquivos novos, 0 alterações em arquivos existentes
- **Componentes**: `industrial-error-manual/config.yaml`, `industrial-stoppage-report/config.yaml`, `industrial_prompts.py`
- **Entidades**: `ErrorCatalogEntry` (6 campos), `StoppageReport` (8 campos)
- **Testes**: Integração com amostras reais (pytest + credenciais AWS)
- **Padrão Brownfield**: Config-as-Code, seguir `bank-statement-sample/config.yaml`

---

## Decisions

### D4-01 — Estratégia de Decomposição de Tarefas

**Opções**:
1. Component-First — criar `industrial_prompts.py` primeiro, depois os dois configs que o referenciam
2. Feature-by-Feature — criar `industrial-error-manual` completo (prompts + config), depois `industrial-stoppage-report` completo
3. Layer-by-Layer — todos os prompts juntos, depois todos os configs juntos, depois todos os testes juntos

Answer:
1
---

### D4-02 — Granularidade das Tarefas

**Opções**:
1. 1 tarefa por arquivo (3 tarefas de criação + 1 de testes = 4 tarefas)
2. 1 tarefa por componente lógico (prompts, error-manual, stoppage-report, validação, testes = 5 tarefas)
3. Granular — separar schema, system prompt e validação por classe (7–8 tarefas)

Answer:
2
---

## Decisions Summary

- D4-01 Estratégia: Component-First — `industrial_prompts.py` primeiro, depois configs
- D4-02 Granularidade: 5 tarefas por componente lógico

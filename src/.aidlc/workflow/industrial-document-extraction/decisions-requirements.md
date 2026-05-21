# Decision Gate D1 — Requirements
# Feature: industrial-document-extraction

## Context Summary

- **Projeto**: GenAIIDP v0.5.11 — acelerador serverless AWS para IDP
- **Tipo**: Brownfield — extensão do pipeline de extração existente
- **Stack**: Python 3.12 / Lambda / Step Functions / Bedrock / Textract
- **Feature**: Extração de alta acurácia para documentos industriais complexos
- **Complexidade**: High — 5 gaps identificados, NFR relevante

---

## Decisions

### D1-01 — Escopo dos Tipos de Documento

Quais tipos de documento industriais estão no escopo desta feature?

**Opções**:
1. Apenas manuais de erros (catálogo de erros por página)
2. Apenas relatórios de parada de linha (códigos de erro + descrições operacionais)
3. Apenas imagens com gráficos (métricas de produção, OEE, tendências)
4. Todos os três tipos acima
5. Outros (especificar)

Answer:
4
---

### D1-02 — Estrutura do Manual de Erros

Confirmando o entendimento sobre os manuais de erros:

Cada página contém um conjunto de erros com: código, descrição, causa e ação corretiva. As páginas são independentes entre si (sem dependência de contexto entre páginas).

**Opções**:
1. Sim, exatamente — cada página é autossuficiente
2. Sim, mas algumas páginas têm continuação (ex: tabelas que quebram entre páginas)
3. Há seções introdutórias/índices que não contêm erros (devem ser ignoradas)
4. Combinação de 2 e 3

Answer:
1
---

### D1-03 — Schema de Saída para Manuais de Erros

Qual é o schema esperado para a extração de um manual de erros?

**Opções**:
1. Lista plana de erros: `[{codigo, descricao, causa, acao_corretiva}]`
2. Agrupado por categoria/sistema: `{categoria: [{codigo, descricao, ...}]}`
3. Com metadados de página: `[{pagina, erros: [{codigo, descricao, ...}]}]`
4. Schema customizado (descrever nos comentários)

Answer:
4.
schemas: component, error_number, error_class, error_text, cause, action
---

### D1-04 — Estrutura dos Relatórios de Parada

Como são estruturados os relatórios de parada de linha?

**Opções**:
1. Formulário estruturado com campos fixos (data, linha, turno, código de erro, duração, descrição)
2. Texto semi-estruturado com campos variáveis por tipo de parada
3. Tabela com múltiplas paradas por relatório
4. Combinação de texto narrativo + tabela de eventos

Answer:
1.
campos: Come, Gone, Group name,	Comment(conteudo será erro number + error text), Priority,	Seconds(tempo total que ficou parado), Operator name,	OperatorNode(relação com o campo Component do PDF)
---

### D1-05 — Gráficos: Tipos e Métricas

Quais tipos de gráficos e métricas precisam ser extraídos das imagens?

**Opções**:
1. Gráficos de barras — valores absolutos por categoria (ex: paradas por tipo)
2. Gráficos de linha — séries temporais (ex: produção por hora/dia)
3. Indicadores/gauges — valores únicos (ex: OEE %, disponibilidade %)
4. Tabelas embutidas em imagens (não gráficos, mas dados tabulares em PNG/JPG)
5. Múltiplos dos acima (especificar quais)

Answer:
5
---

### D1-06 — Volume e Frequência de Processamento

Qual é o volume esperado de documentos?

**Opções**:
1. Baixo — até 10 documentos/dia, processamento sob demanda
2. Médio — 10–100 documentos/dia, processamento em lotes
3. Alto — 100–1.000 documentos/dia, processamento contínuo
4. Muito alto — 1.000+ documentos/dia, requer auto-scaling agressivo

Answer:
2
---

### D1-07 — Tamanho dos Manuais de Erros

Confirmando o volume de páginas por documento:

O contexto indica ~3.000 páginas por manual. Isso está correto?

**Opções**:
1. Sim — ~3.000 páginas por manual (todos os manuais têm esse tamanho)
2. Varia — alguns manuais têm 3.000 páginas, outros são menores (100–500 páginas)
3. O número de páginas relevantes é menor — há muitas páginas sem erros que podem ser filtradas
4. Outro (especificar)

Answer:
1
---

### D1-08 — Acurácia Mínima Aceitável

Qual é a acurácia mínima aceitável para cada tipo de documento?

**Opções**:
1. 90%+ para todos os tipos (tolerância baixa a erros)
2. 95%+ para campos críticos (código de erro, causa), 85%+ para campos descritivos
3. 99%+ — extração deve ser praticamente perfeita (uso em sistemas críticos)
4. Acurácia variável por campo (especificar nos comentários)

Answer:
1
---

### D1-09 — Idioma dos Documentos

Em quais idiomas estão os documentos industriais?

**Opções**:
1. Apenas português (pt-BR)
2. Apenas inglês
3. Português e inglês (documentos mistos ou por fabricante)
4. Múltiplos idiomas incluindo outros (especificar)

Answer:
2
---

### D1-10 — Integração com Sistemas Existentes

A extração precisa se integrar com sistemas externos além do GenAIIDP?

**Opções**:
1. Não — apenas armazenar resultado no S3/DynamoDB do GenAIIDP
2. Sim — exportar para sistema de manutenção (CMMS, SAP PM, etc.)
3. Sim — alimentar base de conhecimento ou sistema de busca
4. Sim — múltiplas integrações (especificar)

Answer:
1
---

### D1-11 — Personas

Diferentes tipos de usuário têm necessidades distintas para esta feature?

**Opções**:
1. Não — usuário único (engenheiro de dados / desenvolvedor que configura o pipeline)
2. Sim — engenheiro de dados (configura) + analista industrial (consome resultados)
3. Sim — múltiplos perfis (especificar)

Answer:
1
---

### D1-12 — Tamanho do Time

Quantos desenvolvedores trabalharão neste projeto?

**Opções**:
1. Solo (1 desenvolvedor)
2. Time pequeno (2–3 desenvolvedores)
3. Time médio (4–8 desenvolvedores)
4. Time grande (9+)

Answer:
3
---

## Decisions Summary

| ID | Decisão | Resposta |
|---|---|---|
| D1-01 | Tipos de documento | Todos os três: manuais de erros, relatórios de parada, imagens com gráficos |
| D1-02 | Estrutura do manual de erros | Cada página é autossuficiente — sem dependência de contexto entre páginas |
| D1-03 | Schema de saída para erros | Customizado: `{component, error_number, error_class, error_text, cause, action}` |
| D1-04 | Estrutura dos relatórios de parada | Formulário estruturado: `{Come, Gone, Group name, Comment, Priority, Seconds, Operator name, OperatorNode}` |
| D1-05 | Tipos de gráficos | Múltiplos: barras, linha, gauges/indicadores, tabelas em imagem |
| D1-06 | Volume de processamento | Médio: 10–100 relatórios de parada/dia (~250 páginas cada) + 1 manual de erros/ano (~3.000 páginas) |
| D1-07 | Tamanho dos manuais | ~3.000 páginas por manual, enviado anualmente. Relatórios de parada: ~250 páginas cada |
| D1-08 | Acurácia mínima | 90%+ para todos os tipos e campos |
| D1-09 | Idioma dos documentos | Apenas inglês |
| D1-10 | Integrações externas | Nenhuma — apenas S3/DynamoDB do GenAIIDP |
| D1-11 | Personas | Não — usuário único (engenheiro de dados / desenvolvedor) |
| D1-12 | Tamanho do time | Time médio (4–8 desenvolvedores) |

## Validation Notes

- � **Volume revisado**: Manual de erros (~3.000 páginas) é enviado **anualmente** — sem pressão de throughput contínuo. Relatórios de parada têm ~250 páginas cada (não formulário de 1 página como assumido inicialmente). Volume de pico real: 100 relatórios/dia × 250 páginas = 25.000 páginas/dia de relatórios.
- ✅ Sem outros conflitos detectados.

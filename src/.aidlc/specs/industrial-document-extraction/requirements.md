# Requirements — industrial-document-extraction

## Summary

- **Total de Stories**: 18 distribuídas em 4 áreas funcionais
- **Prioridade**: 8 High, 7 Medium, 3 Low
- **Tipos de Documento**: Manuais de erros (~3.000 páginas, envio anual), Relatórios de parada (~250 páginas, envio diário), Imagens com gráficos
- **Idioma dos documentos**: Inglês
- **Acurácia mínima**: 90%+ em todos os campos
- **Volume**: 10–100 relatórios/dia + 1 manual/ano (pico real: ~25.000 páginas/dia de relatórios)
- **Personas**: Não geradas — usuário único (engenheiro de dados)

---

## Área 1: Extração de Manuais de Erros

### US-01 — Processamento Paralelo de Páginas de Manual
**Como** engenheiro de dados,
**Quero** que cada página de um manual de erros seja processada como uma unidade independente em paralelo,
**Para que** um manual de ~3.000 páginas seja processado em tempo viável em sua submissão anual.

**Prioridade**: High

**Critérios de Aceitação (EARS)**:
- WHEN um manual de erros é submetido ao pipeline, THEN o sistema SHALL particionar o documento em batches de páginas individuais e disparar extração paralela via Step Functions Map state
- WHEN uma página é processada, THEN o sistema SHALL extrair todos os erros presentes nela sem depender de contexto de outras páginas
- WHEN o processamento paralelo é concluído, THEN o sistema SHALL consolidar os resultados de todas as páginas em um único artefato de saída no S3
- WHERE o manual tem ~3.000 páginas, THEN o sistema SHALL completar o processamento em menos de 4 horas com concorrência configurável
- IF uma página falha na extração, THEN o sistema SHALL registrar o erro, continuar processando as demais páginas e incluir a página com falha no relatório de resultado

---

### US-02 — Extração Estruturada de Catálogo de Erros
**Como** engenheiro de dados,
**Quero** que o sistema extraia os campos de cada erro de acordo com o schema industrial definido,
**Para que** o resultado seja diretamente utilizável em sistemas downstream sem pós-processamento manual.

**Prioridade**: High

**Schema de saída**:
```json
{
  "component": "string",
  "error_number": "string",
  "error_class": "string",
  "error_text": "string",
  "cause": "string",
  "action": "string"
}
```

**Critérios de Aceitação (EARS)**:
- WHEN uma página de manual é processada, THEN o sistema SHALL extrair todos os campos `{component, error_number, error_class, error_text, cause, action}` para cada erro presente
- WHEN um campo não está presente na página, THEN o sistema SHALL retornar `null` para esse campo (não omitir a chave)
- WHEN o texto de um campo contém terminologia técnica industrial (códigos proprietários, abreviações), THEN o sistema SHALL preservar o texto exatamente como aparece no documento, sem normalização ou expansão
- THEN o sistema SHALL atingir acurácia ≥ 90% em todos os campos medida contra ground truth de amostra validada
- WHEN múltiplos erros estão presentes em uma página, THEN o sistema SHALL extrair todos eles como itens separados no array de saída

---

### US-03 — Preservação de Terminologia Técnica Industrial
**Como** engenheiro de dados,
**Quero** que o sistema preserve códigos de erro, nomenclaturas de componentes e termos técnicos exatamente como aparecem no documento,
**Para que** os dados extraídos sejam rastreáveis de volta ao documento original sem ambiguidade.

**Prioridade**: High

**Critérios de Aceitação (EARS)**:
- WHEN o sistema extrai um campo `error_number`, THEN o valor SHALL ser idêntico ao código no documento (ex: "F001", "ALM-23", "E-Stop") sem expansão ou normalização
- WHEN o sistema extrai um campo `component`, THEN o valor SHALL preservar a nomenclatura exata do fabricante (ex: "Axis X1", "Drive Unit A", "PLC-Main")
- WHEN o documento contém abreviações técnicas (ex: "RPM", "kPa", "E-Stop"), THEN o sistema SHALL não expandir nem traduzir esses termos
- WHEN o sistema encontra um termo ambíguo, THEN o sistema SHALL extrair o texto literal e registrar a ambiguidade nos metadados de assessment

---

### US-04 — Configuração de Classe de Documento para Manuais
**Como** engenheiro de dados,
**Quero** configurar uma classe de documento `industrial-error-manual` no config YAML do GenAIIDP,
**Para que** o pipeline aplique automaticamente o schema correto e as instruções de extração específicas para manuais de erros.

**Prioridade**: High

**Critérios de Aceitação (EARS)**:
- WHEN um arquivo é classificado como `industrial-error-manual`, THEN o sistema SHALL usar o schema `{component, error_number, error_class, error_text, cause, action}` para extração
- WHEN a classe `industrial-error-manual` é configurada, THEN o sistema SHALL aplicar o system prompt com vocabulário técnico industrial (sem normalização de termos)
- WHEN a classe é configurada, THEN o sistema SHALL usar processamento page-by-page paralelo em vez do fluxo padrão de documento único
- THEN a configuração SHALL suportar override de modelo Bedrock por classe (ex: Claude 3.5 Sonnet para maior acurácia)

---

## Área 2: Extração de Relatórios de Parada de Linha

### US-05 — Extração de Campos de Relatório de Parada
**Como** engenheiro de dados,
**Quero** que o sistema extraia os campos estruturados de relatórios de parada de linha,
**Para que** os dados de eventos de parada sejam disponibilizados de forma estruturada para análise.

**Prioridade**: High

**Schema de saída**:
```json
{
  "come": "datetime",
  "gone": "datetime",
  "group_name": "string",
  "comment": "string",
  "priority": "string",
  "seconds": "integer",
  "operator_name": "string",
  "operator_node": "string"
}
```

**Critérios de Aceitação (EARS)**:
- WHEN um relatório de parada é processado, THEN o sistema SHALL extrair todos os campos `{come, gone, group_name, comment, priority, seconds, operator_name, operator_node}`
- WHEN o campo `comment` contém `error_number + error_text`, THEN o sistema SHALL extrair o conteúdo completo sem truncamento
- WHEN o campo `operator_node` é extraído, THEN o sistema SHALL preservar o valor exato para permitir correlação com o campo `component` do manual de erros
- WHEN um campo obrigatório não é encontrado no documento, THEN o sistema SHALL retornar `null` e registrar o campo ausente nos metadados
- THEN o sistema SHALL atingir acurácia ≥ 90% em todos os campos

---

### US-06 — Correlação entre Relatório de Parada e Manual de Erros
**Como** engenheiro de dados,
**Quero** que o campo `operator_node` do relatório seja extraído de forma compatível com o campo `component` do manual de erros,
**Para que** seja possível correlacionar eventos de parada com as entradas do catálogo de erros.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN o sistema extrai `operator_node` de um relatório, THEN o valor SHALL ser preservado exatamente como aparece no documento para permitir join com `component` do manual
- WHEN o campo `comment` contém um código de erro identificável (ex: "F001 Motor overload"), THEN o sistema SHALL extrair o conteúdo completo sem separar código e texto
- WHEN os dois tipos de documento são processados, THEN os schemas de saída SHALL usar nomenclatura consistente para campos correlacionáveis

---

### US-07 — Configuração de Classe para Relatórios de Parada
**Como** engenheiro de dados,
**Quero** configurar uma classe `industrial-stoppage-report` no GenAIIDP,
**Para que** o pipeline aplique o schema e as instruções corretas para relatórios de parada.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN um arquivo é classificado como `industrial-stoppage-report`, THEN o sistema SHALL usar o schema de parada definido em D1-04
- WHEN o relatório tem mais de 100 páginas, THEN o sistema SHALL particionar em batches e processar via Step Functions Map state (mesmo mecanismo dos manuais)
- WHEN o relatório tem até 100 páginas, THEN o sistema SHALL processar como documento único sem particionamento
- THEN a configuração SHALL incluir few-shot examples representativos do formato de relatório

---

## Área 3: Extração de Métricas de Gráficos e Imagens

### US-08 — Extração de Métricas de Gráficos de Barras
**Como** engenheiro de dados,
**Quero** que o sistema extraia valores e categorias de gráficos de barras em imagens industriais,
**Para que** métricas como "paradas por tipo" sejam disponibilizadas de forma estruturada.

**Prioridade**: High

**Schema de saída**:
```json
{
  "chart_type": "bar",
  "title": "string",
  "x_axis_label": "string",
  "y_axis_label": "string",
  "unit": "string",
  "series": [{"label": "string", "value": "number"}]
}
```

**Critérios de Aceitação (EARS)**:
- WHEN uma imagem contém um gráfico de barras, THEN o sistema SHALL extrair título, labels dos eixos, unidade de medida e pares `{label, value}` para cada barra
- WHEN os valores no gráfico são legíveis (texto ou números visíveis nas barras/eixos), THEN o sistema SHALL extrair os valores numéricos exatos
- WHEN os valores não são explicitamente rotulados, THEN o sistema SHALL estimar o valor com base na escala do eixo e registrar `estimated: true` nos metadados
- THEN o sistema SHALL atingir acurácia ≥ 90% em valores explicitamente rotulados

---

### US-09 — Extração de Séries Temporais de Gráficos de Linha
**Como** engenheiro de dados,
**Quero** que o sistema extraia pontos de dados de gráficos de linha (séries temporais),
**Para que** tendências de produção e parada ao longo do tempo sejam capturadas.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN uma imagem contém um gráfico de linha, THEN o sistema SHALL extrair título, labels dos eixos, unidade e pontos de dados identificáveis `{x, y}`
- WHEN o gráfico tem múltiplas séries, THEN o sistema SHALL identificar e separar cada série com seu label
- WHEN os pontos de dados não são explicitamente rotulados, THEN o sistema SHALL extrair os pontos visíveis e registrar `estimated: true`
- WHEN o eixo X representa tempo, THEN o sistema SHALL preservar o formato de data/hora exatamente como aparece no gráfico

---

### US-10 — Extração de Indicadores e Gauges
**Como** engenheiro de dados,
**Quero** que o sistema extraia valores de indicadores e gauges (OEE %, disponibilidade, performance),
**Para que** KPIs industriais sejam capturados de forma estruturada.

**Prioridade**: Medium

**Schema de saída**:
```json
{
  "chart_type": "gauge",
  "label": "string",
  "value": "number",
  "unit": "string",
  "target": "number"
}
```

**Critérios de Aceitação (EARS)**:
- WHEN uma imagem contém um gauge ou indicador numérico, THEN o sistema SHALL extrair label, valor atual, unidade e valor alvo (se presente)
- WHEN múltiplos indicadores estão presentes na mesma imagem, THEN o sistema SHALL extrair cada um como item separado
- THEN o sistema SHALL atingir acurácia ≥ 90% em valores explicitamente exibidos

---

### US-11 — Extração de Tabelas Embutidas em Imagens
**Como** engenheiro de dados,
**Quero** que o sistema extraia dados tabulares de imagens (tabelas em PNG/JPG),
**Para que** dados que não estão em PDF estruturado também sejam capturados.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN uma imagem contém uma tabela, THEN o sistema SHALL extrair cabeçalhos de coluna e linhas de dados como array de objetos
- WHEN a tabela tem células mescladas, THEN o sistema SHALL replicar o valor da célula mesclada para cada linha afetada
- THEN o sistema SHALL atingir acurácia ≥ 90% em células com texto legível

---

### US-12 — Configuração de Classe para Imagens com Gráficos
**Como** engenheiro de dados,
**Quero** configurar uma classe `industrial-chart-image` no GenAIIDP,
**Para que** o pipeline aplique instruções especializadas para interpretação de gráficos industriais.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN um arquivo é classificado como `industrial-chart-image`, THEN o sistema SHALL usar Bedrock OCR (não Textract) como backend de OCR, pois Textract não processa imagens com gráficos adequadamente
- WHEN a classe é configurada, THEN o sistema SHALL incluir no system prompt instruções específicas para identificar tipo de gráfico antes de extrair dados
- THEN a configuração SHALL suportar schema dinâmico baseado no tipo de gráfico detectado (bar, line, gauge, table)

---

## Área 4: Escalabilidade e NFR

### US-13 — Particionamento de Documentos com Muitas Páginas
**Como** engenheiro de dados,
**Quero** que o sistema processe documentos de centenas a milhares de páginas sem timeout ou falha de payload,
**Para que** tanto manuais anuais (~3.000 páginas) quanto relatórios de parada (~250 páginas) sejam processados de forma confiável.

**Prioridade**: High

**Critérios de Aceitação (EARS)**:
- WHEN um documento tem mais de 100 páginas, THEN o sistema SHALL particionar automaticamente em batches de páginas e orquestrar via Step Functions Map state
- WHEN o texto de um batch excede 256KB, THEN o sistema SHALL usar S3 como intermediário de payload (não passar texto diretamente no Step Functions state)
- WHEN uma invocação Lambda atinge 12 minutos (80% do timeout), THEN o sistema SHALL salvar checkpoint e retornar resultado parcial para o orquestrador
- WHEN o processamento de um manual de ~3.000 páginas é iniciado, THEN o sistema SHALL completar em menos de 4 horas com concorrência padrão configurada
- WHEN o processamento de um relatório de ~250 páginas é iniciado, THEN o sistema SHALL completar em menos de 30 minutos com concorrência padrão configurada
- WHEN o processamento é concluído, THEN o sistema SHALL consolidar todos os resultados parciais em um único artefato final no S3

---

### US-14 — Controle de Concorrência por Tipo de Documento
**Como** engenheiro de dados,
**Quero** configurar a concorrência máxima separadamente para cada tipo de documento,
**Para que** manuais grandes não saturem as quotas do Bedrock enquanto relatórios pequenos são processados rapidamente.

**Prioridade**: High

**Critérios de Aceitação (EARS)**:
- WHEN a classe `industrial-error-manual` é configurada, THEN o sistema SHALL suportar configuração de `max_concurrent_pages` independente do `MAX_CONCURRENT` global
- WHEN o Bedrock retorna ThrottlingException, THEN o sistema SHALL aplicar backoff exponencial com jitter e retentar automaticamente sem falhar o documento
- WHEN múltiplos documentos grandes são submetidos simultaneamente, THEN o sistema SHALL respeitar os limites de concorrência configurados sem ultrapassar quotas do Bedrock
- THEN a configuração de concorrência SHALL ser ajustável por classe de documento no config YAML sem necessidade de redeploy

---

### US-15 — Monitoramento de Progresso de Documentos Longos
**Como** engenheiro de dados,
**Quero** acompanhar o progresso do processamento de documentos longos (manual anual de ~3.000 páginas ou relatório de ~250 páginas),
**Para que** eu saiba quantas páginas foram processadas e possa estimar o tempo restante.

**Prioridade**: Medium

**Critérios de Aceitação (EARS)**:
- WHEN um documento com mais de 100 páginas está sendo processado, THEN o sistema SHALL atualizar o status no DynamoDB com `{pages_total, pages_completed, pages_failed, estimated_completion}` a cada batch concluído
- WHEN uma página falha, THEN o sistema SHALL registrar `{page_number, error_type, error_message}` no registro de status sem interromper o processamento das demais
- WHEN o processamento é concluído, THEN o sistema SHALL incluir no resultado final um sumário de `{total_errors_extracted, pages_processed, pages_failed, processing_time_seconds}`

---

### US-16 — Filtragem de Páginas Sem Conteúdo de Erro
**Como** engenheiro de dados,
**Quero** que o sistema identifique e pule páginas que não contêm erros (índices, capas, páginas em branco),
**Para que** o custo de processamento seja reduzido e o tempo total diminua.

**Prioridade**: Low

**Critérios de Aceitação (EARS)**:
- WHEN uma página é submetida para extração, THEN o sistema SHALL primeiro verificar se a página contém conteúdo de erro antes de invocar o agente de extração completo
- WHEN uma página é identificada como não contendo erros (ex: índice, capa, página em branco), THEN o sistema SHALL pular a extração e registrar `{page_number, skipped: true, reason}` no resultado
- WHEN a filtragem é aplicada, THEN o sistema SHALL reduzir o número de invocações do Bedrock em pelo menos 10% para manuais com páginas de índice/capa

---

### US-17 — Custo por Documento
**Como** engenheiro de dados,
**Quero** que o sistema registre o custo estimado de tokens Bedrock por documento processado,
**Para que** eu possa monitorar e otimizar os custos de processamento.

**Prioridade**: Low

**Critérios de Aceitação (EARS)**:
- WHEN um documento é processado, THEN o sistema SHALL registrar `{input_tokens, output_tokens, cache_read_tokens, cache_write_tokens}` agregados de todas as páginas
- WHEN o resultado é salvo no DynamoDB, THEN o registro SHALL incluir o campo `bedrock_usage` com os totais de tokens por documento
- WHEN prompt caching está habilitado para a classe, THEN o sistema SHALL registrar separadamente os tokens lidos do cache vs. tokens novos

---

### US-18 — Validação de Acurácia com Assessment
**Como** engenheiro de dados,
**Quero** que o assessment do GenAIIDP avalie a confiança de cada campo extraído dos documentos industriais,
**Para que** campos com baixa confiança sejam identificados para revisão manual.

**Prioridade**: Low

**Critérios de Aceitação (EARS)**:
- WHEN o assessment é habilitado para uma classe industrial, THEN o sistema SHALL avaliar a confiança de cada campo extraído em escala 0–1
- WHEN um campo recebe confiança < 0.7, THEN o sistema SHALL marcar o campo com `low_confidence: true` no resultado
- WHEN o assessment é concluído, THEN o resultado SHALL incluir `assessment_score` agregado por documento e por campo
- THEN o assessment SHALL ser configurável por classe (habilitado/desabilitado) no config YAML

---

## Restrições e Premissas

- **Idioma dos documentos**: Inglês (todos os tipos)
- **Integração**: Apenas S3/DynamoDB do GenAIIDP — sem integrações externas nesta fase
- **Personas**: Não aplicável — usuário único (engenheiro de dados)
- **Acurácia mínima**: 90%+ em todos os campos e tipos de documento
- **Manual de erros**: ~3.000 páginas, enviado **anualmente** — processamento único, sem pressão de throughput contínuo
- **Relatório de parada**: ~250 páginas, enviado **diariamente** — volume de pico: 100 relatórios/dia × 250 páginas = 25.000 páginas/dia
- **Threshold de particionamento**: documentos com mais de 100 páginas são particionados automaticamente (aplica-se a ambos os tipos)
- **Timeout Lambda**: 15 minutos — documentos grandes requerem particionamento obrigatório
- **Payload Step Functions**: 256KB — texto de documentos grandes deve passar via S3

# Tech Stack: Sistema Multi-Agêntico de Propostas AWS

> Documento complementar ao `vision.md`. Define stack tecnológica, padrões arquiteturais e decisões técnicas baseadas em boas práticas de orquestração multi-agentes.

---

## 1. Runtime & Linguagem

| Camada | Tecnologia | Versão | Justificativa |
|--------|-----------|--------|---------------|
| Linguagem principal | Python | 3.12+ | SDK Bedrock nativo, ecossistema de dados, Strands Agents |
| MCP Servers (tools) | Node.js | 18+ | Requisito dos servidores MCP reutilizados (Pricing Calculator, Draw.io) |
| Package manager | uv / pip | — | `uv` preferido para velocidade; fallback `pip` |
| Bundler (Node) | esbuild | — | Build dos MCP servers em single-file CJS |

---

## 2. Framework de Agentes

| Componente | Tecnologia | Referência |
|------------|-----------|------------|
| Orquestração | **Strands Agents** | Framework Python para agentes com tool-use, steering e padrão Agent-as-Tool |
| Runtime gerenciado | **Amazon Bedrock AgentCore** | Deploy, invocação e monitoramento dos agentes em produção |
| Comunicação inter-agentes | **Agent-as-Tool** (A2A) | Cada sub-agente exposto como `@tool` com template de contexto selecionado |
| Descoberta de tools | **AgentCore Gateway** | Busca semântica de tools MCP em tempo de execução — evita Agent Cards verbosos |

### Padrão A2A Prompt Template (do blog)

```python
A2A_PROMPT_TEMPLATE = """VOCÊ ESTÁ EM MODO COLABORATIVO COM OUTRO AGENTE.
    Sua tarefa: {task}
    Dados de contexto: {context_data}
    Retorno esperado: {output_specification}
    Critério de sucesso: {completion_criteria}
    Importante: sua saída será consumida por outro agente.
    Não tente ser completo. Seja preciso no seu escopo."""
```

---

## 3. Modelos de LLM

| Papel | Modelo | Justificativa |
|-------|--------|---------------|
| Agentes principais (Interpretador, Arquiteto, Calculadora, Diagramador) | **Claude Haiku 4.5** (`global.anthropic.claude-haiku-4-5-*`) | Melhor relação custo × qualidade × latência comprovada nos experimentos do blog |
| Orquestrador | **Claude Haiku 4.5** | Mesmo modelo; escopo controlado via Steering |
| Steering (supervisor) | **Amazon Nova Lite** (`global.amazon.nova-2-lite-v1:0`) | Modelo econômico validado como supervisor eficaz — não exige modelo grande |
| Fallback / tarefas complexas | **Claude Sonnet 4.5** | Apenas quando Haiku não atinge qualidade esperada em tasks específicas |

> **Decisão**: Modelos maiores (Opus) **não** são default. Experimentos mostram que Haiku + Steering entrega qualidade equivalente com fração do custo e latência.

---

## 4. Controle de Alucinações (Boas Práticas do Blog)

### 4.1 Princípios Arquiteturais

1. **Clareza absoluta de responsabilidades** — cada agente com uma única responsabilidade bem definida
2. **Minimalismo contextual** — passar apenas informação necessária para a task (contexto certo ≠ contexto completo)
3. **Roteamento correto** — informação suficiente sobre capacidades para atribuição adequada

### 4.2 Mecanismos Implementados

| Mecanismo | Como aplicar |
|-----------|-------------|
| **Model Steering** | `LLMSteeringHandler` com Nova Lite valida saída de cada agente contra regras de escopo |
| **Seleção contextual** | Orquestrador mantém "perfil contextual" por agente — não acumula histórico |
| **Tools mínimas por agente** | Cada agente recebe apenas ferramentas do seu domínio (extrator sem `python_repl`, etc.) |
| **Validação de schema** | Output de cada agente validado contra schema esperado antes de passar ao próximo |
| **Guardrails** | Amazon Bedrock Guardrails entre agentes para validar mensagens (Automated Reasoning checks) |
| **Evaluations** | AgentCore Evaluations com avaliadores built-in (correctness, tool selection accuracy) |

### 4.3 Métricas de Detecção

- Artefatos criados vs. esperados (1 arquivo por fase)
- Conformidade de estrutura (schema validation)
- Duração de execução (variações indicam comportamento imprevisível)
- Consumo de recursos (CPU elevado = operações não solicitadas)

---

## 5. MCP Servers (Tools dos Agentes)

### 5.1 Agente Calculadora → AWS Pricing Calculator MCP

| Item | Detalhe |
|------|---------|
| Repositório | [`aws-samples/sample-aws-pricing-calculator-mcp`](https://github.com/aws-samples/sample-aws-pricing-calculator-mcp) |
| Comunicação | stdio (JSON-RPC) — processo filho do agente |
| Credenciais AWS | **Não requer** — usa APIs públicas do CloudFront CDN |
| Tools disponíveis | `search_services`, `get_service_fields`, `create_estimate`, `add_service`, `export_estimate`, `import_estimate` |
| Output | URL compartilhável do calculator.aws |
| Instalação | `npx -y sample-aws-pricing-calculator-mcp@latest` |

### 5.2 Agente Diagramador → Draw.io Architect (Kiro Power)

| Item | Detalhe |
|------|---------|
| Repositório | [`dfriveros11/drawio-power`](https://github.com/dfriveros11/drawio-power) |
| Comunicação | MCP over stdio |
| Capacidades | 18 MCP tools, 300+ ícones AWS, auto edge routing, estilos sync/async |
| Output | Arquivo `.drawio` (XML) |
| Requisitos | Node.js 18+ |

### 5.3 Configuração MCP (mcp.json)

```json
{
  "aws-pricing-calculator-mcp-server": {
    "command": "npx",
    "args": ["-y", "sample-aws-pricing-calculator-mcp@latest"]
  },
  "drawio-architect": {
    "command": "node",
    "args": ["./mcp-servers/drawio-power/dist/server.js"]
  }
}
```

---

## 6. Frontend

| Componente | Tecnologia | Notas |
|------------|-----------|-------|
| MVP | **Streamlit** | Prototipagem rápida; input de texto + exibição de artefatos |
| Upload | Streamlit file_uploader | Aceita texto livre, transcrições, anotações |
| Visualização de diagrama | Embed `.drawio` ou render SVG | Conversão drawio → SVG via CLI |
| Link da calculadora | Iframe / hyperlink | URL do calculator.aws |

---

## 7. Infraestrutura & Deploy

| Camada | Opção MVP | Opção Produção |
|--------|-----------|----------------|
| Compute (agentes) | AWS Fargate | Amazon Bedrock AgentCore (runtime gerenciado) |
| API | API Gateway (REST) | API Gateway + Lambda Authorizer |
| Frontend hosting | Fargate ou ECS | CloudFront + S3 (se SPA) ou Fargate |
| Observabilidade | CloudWatch Logs + X-Ray | AgentCore Evaluations + Guardrails |
| IaC | AWS CDK (Python) | — |
| CI/CD | CodePipeline ou GitHub Actions | — |

---

## 8. Arquitetura dos Agentes

```
┌─────────────────────────────────────────────────────────────┐
│                      ORQUESTRADOR                            │
│  (Claude Haiku 4.5 + Steering: Nova Lite)                   │
│  Tools: [interpret, architect, calculate, diagram]           │
└────────────┬──────────┬──────────────┬──────────────────────┘
             │          │              │
    ┌────────▼───┐ ┌────▼─────┐  ┌────▼──────┐  ┌───────────┐
    │Interpretador│ │ Arquiteto │  │Calculadora│  │Diagramador│
    │            │ │           │  │           │  │           │
    │Tools:      │ │Tools:     │  │Tools:     │  │Tools:     │
    │- file_read │ │- file_read│  │- MCP:     │  │- MCP:     │
    │- (nenhuma  │ │- file_write│ │  pricing  │  │  drawio   │
    │  extra)    │ │           │  │  calculator│ │  architect │
    └────────────┘ └───────────┘  └───────────┘  └───────────┘
```

**Fluxo:**
1. Interpretador extrai requisitos → JSON estruturado
2. Arquiteto seleciona serviços + trade-offs → arquitetura JSON
3. **Paralelização**: Calculadora + Diagramador executam simultaneamente
4. Orquestrador consolida artefatos finais

---

## 9. Estrutura de Projeto

```
multi-agent-proposals/
├── agents/
│   ├── orchestrator.py          # Orquestrador + Steering config
│   ├── interpreter.py           # Agente Interpretador
│   ├── architect.py             # Agente Arquiteto
│   ├── calculator.py            # Agente Calculadora (wrapper MCP)
│   └── diagrammer.py            # Agente Diagramador (wrapper MCP)
├── mcp-servers/
│   ├── pricing-calculator/      # git submodule ou npm dep
│   └── drawio-power/            # git submodule
├── prompts/
│   ├── system_prompts.py        # System prompts por agente
│   ├── steering_prompts.py      # Regras do Steering supervisor
│   └── a2a_templates.py         # Templates Agent-as-Tool
├── schemas/
│   ├── requirements.json        # Schema output do Interpretador
│   ├── architecture.json        # Schema output do Arquiteto
│   └── estimate.json            # Schema output da Calculadora
├── app/
│   └── streamlit_app.py         # Frontend Streamlit
├── infra/
│   └── cdk/                     # AWS CDK stack
├── tests/
│   ├── test_orchestrator.py
│   ├── test_interpreter.py
│   └── ...
├── mcp.json                     # Configuração MCP servers
├── pyproject.toml
└── README.md
```

---

## 10. Dependências Python

```toml
[project]
requires-python = ">=3.12"
dependencies = [
    "strands-agents>=0.1",
    "strands-agents-tools>=0.1",
    "boto3>=1.35",
    "streamlit>=1.38",
    "pydantic>=2.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "ruff>=0.5",
    "mypy>=1.10",
]
```

---

## 11. Padrões de Código

| Aspecto | Padrão |
|---------|--------|
| Type hints | Obrigatório (mypy strict) |
| Validação I/O | Pydantic models para input/output de cada agente |
| Logging | `structlog` com correlation_id por execução |
| Testes | pytest; mocks dos MCP servers para unit tests |
| Linter | ruff (black + isort + flake8 rules) |
| Docstrings | Google style |

---

## 12. Decisões Técnicas Importantes

| Decisão | Escolha | Alternativa descartada | Motivo |
|---------|---------|----------------------|--------|
| Framework de agentes | Strands Agents | LangGraph, CrewAI | Nativo AWS, suporte a Steering, Agent-as-Tool, AgentCore integration |
| Padrão de comunicação | Agent-as-Tool (local) | A2A protocol (distribuído) | MVP não precisa de agentes distribuídos; evita overhead de contexto acumulado |
| Modelo principal | Claude Haiku 4.5 | Claude Sonnet/Opus | Blog demonstra qualidade equivalente com melhor latência e custo |
| Diagrams | Draw.io via MCP | Python `diagrams` lib, Mermaid | Output profissional (.drawio) editável, 300+ ícones AWS nativos |
| Pricing | MCP Pricing Calculator | API Pricing List + cálculo manual | URL compartilhável do calculator.aws, sem credenciais AWS |
| Steering model | Amazon Nova Lite | Mesmo modelo do agente | Reduz custo mantendo eficácia de supervisão |

---

## 13. Segurança

- MCP servers executam como processos filhos locais (não expostos à rede)
- Pricing Calculator MCP não transmite credenciais AWS
- Bedrock Guardrails valida mensagens inter-agentes (previne data fabrication)
- Inputs sanitizados contra injection (HTML/XML) antes de enviar a APIs
- Sem PII nos payloads de estimativa (apenas parâmetros de configuração de pricing)

---

## 14. Observabilidade & Qualidade

```
┌─────────────────────────────────────────────┐
│          CAMADA DE OBSERVABILIDADE           │
├─────────────────────────────────────────────┤
│ Runtime:                                     │
│  • Model Steering (Nova Lite) — validação   │
│    em tempo real de escopo                   │
│  • Bedrock Guardrails — Automated Reasoning │
│                                              │
│ Pós-execução:                                │
│  • AgentCore Evaluations — 13 avaliadores   │
│    (correctness, helpfulness, tool accuracy) │
│  • Schema validation — output vs. expected  │
│  • CloudWatch Metrics — latência, tokens    │
│  • X-Ray — trace distribuído do pipeline    │
└─────────────────────────────────────────────┘
```

---

## Referências

- [Minimizando alucinações em orquestrações multi-agentes](https://aws.amazon.com/pt/blogs/aws-brasil/minimizando-alucinacoes-em-orquestracoes-multi-agentes/) — Neuton Assis, AWS Blog Brasil (Mai 2026)
- [AWS Pricing Calculator MCP Server](https://github.com/aws-samples/sample-aws-pricing-calculator-mcp) — aws-samples
- [Draw.io Architect — Kiro Power](https://github.com/dfriveros11/drawio-power) — dfriveros11
- [Amazon Bedrock AgentCore](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-core.html)
- [Strands Agents](https://github.com/strands-agents/strands-agents)

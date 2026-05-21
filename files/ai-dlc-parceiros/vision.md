# Workshop Vision: Sistema Multi-Agêntico de Propostas AWS

## Target Customer

Arquitetos e engenheiros de soluções em parceiros AWS que precisam montar propostas técnicas (arquitetura + custos) para clientes a partir de descrições de problemas com níveis variados de detalhe técnico.

## Today Statement

Hoje, arquitetos de soluções em parceiros AWS precisam montar manualmente calculadoras de custo e diagramas de arquitetura quando recebem uma descrição de problema de um cliente. Eles precisam de uma forma de gerar propostas técnicas com arquiteturas, trade-offs e estimativas de custo de forma rápida e consistente.

## How Might We

Como podemos automatizar a geração de arquiteturas AWS e estimativas de custo a partir da descrição de um problema de cliente, reduzindo o trabalho manual de diagramação e cálculo?

## North Star

Deployar um sistema multi-agêntico com AgentCore para geração de arquiteturas e calculadoras AWS em 1 semana (MVP) para reduzir o tempo de proposta de 1 semana para 1 dia e triplicar o volume de propostas entregues por mês, mantendo qualidade suficiente para dispensar revisões aprofundadas frequentes.

## Use Case

Sistema multi-agêntico com Amazon Bedrock AgentCore composto por agentes especializados:

1. **Agente Interpretador** — recebe a descrição do cliente e extrai requisitos técnicos
2. **Agente Arquiteto** — seleciona serviços AWS e monta opções de arquitetura com trade-offs
3. **Agente Calculadora** — gera estimativa de custos baseada na arquitetura proposta
4. **Agente Diagramador** — produz o diagrama de arquitetura
5. **Orquestrador** — coordena o fluxo entre agentes

**Por que essa abordagem:** Permite paralelização (calculadora e diagrama podem rodar simultaneamente após a arquitetura ser definida), especialização de cada agente no seu domínio, e evolução independente de cada componente.

**Alternativas descartadas:** Solução monolítica (um único prompt/agente fazendo tudo) — menos escalável, mais difícil de iterar e de manter qualidade em cada etapa.

## Success Vision

O arquiteto do parceiro recebe a descrição do problema do cliente, cola suas anotações ou transcrição no sistema via navegador, e em minutos recebe de volta três artefatos prontos: o diagrama de arquitetura, a calculadora de custos montada e compartilhável, e uma apresentação de proposta com os custos do projeto. O que antes tomava uma semana inteira agora libera o profissional para focar na execução do projeto ou captar novos clientes.

## Success Criteria

| Métrica | Baseline | Target | Como medir |
|---------|----------|--------|------------|
| Tempo de entrega da proposta | ~1 semana | 1 dia | Tempo entre input e entrega dos artefatos |
| Volume de propostas/mês por arquiteto | ~35 | ~105 (3x) | Contagem de propostas entregues |
| Taxa de revisões aprofundadas | ~33% | ≤10% | Proporção de propostas que precisam revisão significativa antes de enviar ao cliente |

## Technical Context

- **Tipo de projeto:** Greenfield
- **Linguagem:** Python (Bedrock SDK)
- **Frontend:** Streamlit (MVP)
- **Infra:** Serverless (Lambda + API Gateway) ou Fargate
- **Agentes:** Amazon Bedrock AgentCore
- **Diagramas:** Diagrams-as-code (biblioteca Python `diagrams` ou Mermaid)
- **Cloud:** AWS
- **Compliance:** Sem restrições específicas
- **Código exemplo existente:** Nenhum — padrões serão definidos durante o desenvolvimento

> Nota: O `tech-env.md` completo deve ser finalizado pelo time de engenharia cobrindo stack detalhada, bibliotecas proibidas, e exemplos de código para endpoint, função e teste.

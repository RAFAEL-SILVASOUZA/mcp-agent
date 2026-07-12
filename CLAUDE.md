# mcp-agent

MCP server que expõe um agente LangGraph com LLM local através da tool `ask_local_agent`. Arquitetura, instalação e configuração estão no `README.md`.

## Delegue tarefas mecânicas ao agente local

Este ambiente tem a tool **`ask_local_agent`** (MCP server `local-agent`) — um LLM local gratuito. **Prefira delegar a ela** para economizar tokens do modelo principal.

**Delegue:** exploração e análise de projeto, leitura ou resumo de múltiplos arquivos, grep no código, listagem de estrutura de diretórios, geração de boilerplate, refatoração mecânica, testes unitários, análise de logs longos.

**Não delegue:** decisões de arquitetura ou design, tarefas que dependem do contexto da conversa atual, respostas diretas ao usuário.

**Sempre confira** os fatos críticos da resposta do agente local — nomes de arquivo, caminhos, código citado — antes de agir. LLMs locais alucinam mais que o modelo principal.

Manual detalhado, gatilhos e exemplos: skill `local-agent-orchestrator` (modo orquestrador: toda manipulação de arquivos delegada ao agente local, com auditoria).

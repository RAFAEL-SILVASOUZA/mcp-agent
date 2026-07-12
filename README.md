# mcp-agent

MCP server que expõe um agente LangGraph com LLM local como ferramenta para outros agentes de IA. Use para delegar tarefas mecânicas (leitura de arquivos, grep, shell, geração de boilerplate) ao modelo local e economizar tokens do modelo principal.

## Pré-requisitos

- Python 3.11+ (com `pip` disponível)
- Um servidor LLM local compatível com a API OpenAI (LM Studio, Ollama, llama.cpp, etc.) rodando

## Instalação

```powershell
git clone <repo> C:\Projetos\mcp-agent
```

Só isso. As dependências são instaladas automaticamente na primeira vez que o servidor MCP é iniciado — não há `pip install` manual nem `.venv` a criar.

> **Primeira inicialização demora** (uns 30-60 s) enquanto o `pip install` roda em segundo plano. Se o cliente MCP reclamar de timeout, reinicie o servidor — as dependências já estarão prontas no segundo boot.

---

## Configuração

Adicione o servidor à configuração MCP do seu agente. O bloco é sempre o mesmo:

```json
{
  "mcpServers": {
    "local-agent": {
      "command": "python",
      "args": ["-m", "mcp_agent"],
      "env": {
        "PYTHONPATH": "C:\\Projetos\\mcp-agent\\src",
        "LOCAL_LLM_URL": "http://localhost:1234/v1",
        "LOCAL_LLM_API_KEY": "local",
        "LOCAL_LLM_MODEL": "nome-do-modelo",
        "AGENT_MAX_ITERATIONS": "10",
        "SESSION_MEMORY": "false"
      }
    }
  }
}
```

Ajuste:
- **`command`** — `python` ou `python3` conforme o seu sistema, ou o caminho absoluto de um Python 3.11+.
- **`PYTHONPATH`** — caminho absoluto para a pasta `src` do repositório clonado. **Obrigatório**: é como o servidor se localiza.
- **`LOCAL_LLM_*`** — endereço e modelo do seu servidor LLM local.

### Onde colocar o bloco

| Agente | Arquivo |
|---|---|
| Claude Code | `.mcp.json` na raiz do projeto, ou via `claude mcp add` (abaixo) |
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json` (Windows) / `~/Library/Application Support/Claude/claude_desktop_config.json` (Mac) |
| Cursor | `%USERPROFILE%\.cursor\mcp.json` (Windows) / `~/.cursor/mcp.json` (Mac/Linux) — ou `.cursor/mcp.json` na raiz do projeto |
| Windsurf | `%USERPROFILE%\.codeium\windsurf\mcp_config.json` (Windows) / `~/.codeium/windsurf/mcp_config.json` (Mac/Linux) |
| Cline (VS Code) | `settings.json` do VS Code, sob a chave `cline.mcpServers` |

### Claude Code via CLI

Registro com escopo de usuário (vale em todos os projetos):

```powershell
claude mcp add local-agent `
  --scope user `
  --env "PYTHONPATH=C:\Projetos\mcp-agent\src" `
  --env "LOCAL_LLM_URL=http://localhost:1234/v1" `
  --env "LOCAL_LLM_API_KEY=local" `
  --env "LOCAL_LLM_MODEL=nome-do-modelo" `
  --env "AGENT_MAX_ITERATIONS=10" `
  -- python -m mcp_agent
```

Verificar: `claude mcp list` &nbsp;·&nbsp; Remover: `claude mcp remove local-agent --scope user`

---

## Variáveis de ambiente

| Variável | Obrigatória | Descrição | Padrão |
|---|---|---|---|
| `PYTHONPATH` | sim | Caminho absoluto para `src` do repositório clonado | — |
| `LOCAL_LLM_URL` | não | URL base do servidor LLM local (API OpenAI) | `http://localhost:1234/v1` |
| `LOCAL_LLM_API_KEY` | não | API key (qualquer valor não-vazio) | `local` |
| `LOCAL_LLM_MODEL` | não | Nome exato do modelo carregado no servidor | `local-model` |
| `AGENT_MAX_ITERATIONS` | não | Limite de iterações do agente por chamada | `10` |
| `SESSION_MEMORY` | nao | Ativa memoria persistente em SQLite (`true` ou `false`) | `false` |
| `SESSION_MEMORY_DB` | nao | Caminho do arquivo SQLite de checkpoints | `mcp_agent_checkpoints.sqlite3` |

> O diretório de trabalho **não** é mais variável de ambiente — vem por chamada, no parâmetro `workspace_root` da tool.

---

## Ferramenta: `ask_local_agent`

| Parâmetro | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `task` | `string` | sim | Tarefa a executar. Seja específico — inclua caminhos e formato esperado. |
| `workspace_root` | `string` | sim | Caminho absoluto do projeto onde o agente deve trabalhar. |
| `session_id` | `string` | quando a memoria estiver ativa | UUID da sessao; reutilize o mesmo valor para continuar a conversa. |

Quando `SESSION_MEMORY=true`, o agente persiste checkpoints do LangGraph no
SQLite e todas as chamadas precisam informar um `session_id` valido. Quando a
variavel esta ausente ou vale `false`, o comportamento permanece sem memoria e
`session_id` pode ser omitido.

O agente local tem acesso a: `read_file`, `create_file`, `edit_file`, `list_files`, `grep`, `run_shell`.

### Exemplo de uso no chat

```
Use ask_local_agent para listar os arquivos .ts em src/ e dizer quais exportam um hook React.
workspace_root: C:\Projetos\meu-app
```

---

## Servidores locais compatíveis

Qualquer servidor que implemente a API OpenAI (`/v1/chat/completions`):

| Servidor | URL padrão |
|---|---|
| llama.cpp | `http://localhost:8080/v1` |
| Ollama | `http://localhost:11434/v1` |
| LM Studio | `http://localhost:1234/v1` |
| Jan | `http://localhost:1337/v1` |
| vLLM | `http://localhost:8000/v1` |

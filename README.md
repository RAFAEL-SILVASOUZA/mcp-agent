# mcp-agent

MCP server que expõe um agente LangGraph com LLM local como ferramenta para outros agentes de IA. Use para delegar tarefas mecânicas (leitura de arquivos, grep, shell, geração de boilerplate) ao modelo local e economizar tokens do modelo principal.

## Pré-requisitos

- Python 3.11+ (com `pip` disponível)
- Um servidor LLM local compatível com a API OpenAI (LM Studio, Ollama, llama.cpp, etc.) rodando

## Instalação

```powershell
git clone <repo> C:\Projetos\mcp-agent
```

Só isso. As dependências são instaladas automaticamente na primeira vez que o servidor MCP é iniciado — não há `pip install` manual nem `.venv` a criar. Não existe `requirements.txt`: as dependências ficam declaradas no `pyproject.toml`, e é de lá que o bootstrap as lê.

> **Primeira inicialização demora** (uns 30-60 s) enquanto o `pip install` roda em segundo plano. Se o cliente MCP reclamar de timeout, reinicie o servidor — as dependências já estarão prontas no segundo boot.

### Instalação manual (opcional)

O bootstrap automático só roda quando o servidor é iniciado com `python -m mcp_agent`. Se você preferir instalar as dependências você mesmo (por exemplo, para usar uma `.venv` dedicada e iniciar com `-m mcp_agent.server`, que não faz bootstrap):

```powershell
cd C:\Projetos\mcp-agent
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

O `pip install -e .` lê as dependências do `pyproject.toml`. Depois, aponte o `command` da configuração MCP para `.venv\Scripts\python.exe`.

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
| `LOCAL_LLM_URL` | não | URL base do servidor LLM local (API OpenAI) | `http://192.168.18.223:1234/v1` — defina a sua |
| `LOCAL_LLM_API_KEY` | não | API key (qualquer valor não-vazio) | `local` |
| `LOCAL_LLM_MODEL` | não | Nome exato do modelo carregado no servidor | `local-model` |
| `AGENT_MAX_ITERATIONS` | não | Limite de iterações do agente por chamada (recursion limit do LangGraph = 3× esse valor) | `10` |
| `LLM_REQUEST_TIMEOUT` | não | Timeout (s) de **uma** requisição ao LLM local | `300` |
| `LLM_TIMEOUT` | não | Timeout (s) da execução **inteira** do agente (várias requisições + tools); deve ser bem maior que `LLM_REQUEST_TIMEOUT` | `900` |
| `SESSION_MEMORY` | não | Ativa memória persistente em SQLite (`true` ou `false`; qualquer outro valor derruba o servidor no boot) | `false` |
| `SESSION_MEMORY_DB` | não | Caminho do arquivo SQLite de checkpoints (o diretório pai é criado automaticamente) | `__db__/mcp_agent_checkpoints.sqlite3`, relativo ao diretório de trabalho do servidor |

> O diretório de trabalho **não** é mais variável de ambiente — vem por chamada, no parâmetro `workspace_root` da tool.

---

## Ferramenta: `ask_local_agent`

| Parâmetro | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `task` | `string` | sim | Tarefa a executar. Seja específico — inclua caminhos e formato esperado. |
| `workspace_root` | `string` | sim | Caminho absoluto do projeto onde o agente deve trabalhar. |
| `session_id` | `string` | quando a memória estiver ativa | UUID v4 da sessão; reutilize o mesmo valor para continuar a conversa. |

### Memória de sessão

Quando `SESSION_MEMORY=true`, o agente persiste checkpoints do LangGraph em
SQLite (caminho em `SESSION_MEMORY_DB`) e **toda** chamada precisa informar um
`session_id` — obrigatoriamente um UUID válido; a descrição da tool e as
instruções do servidor já anunciam isso ao agente cliente. Quando a variável
está ausente ou vale `false`, o comportamento permanece sem memória e
`session_id` é ignorado.

O agente local tem acesso a: `read_file`, `create_file`, `edit_file`, `list_files`, `grep`, `run_shell`, `check_syntax`.

`check_syntax` verifica erros de sintaxe em arquivos `.py`, `.json` e `.toml` usando os parsers nativos da stdlib Python (`ast`, `json`, `tomllib`). Aceita um arquivo ou diretório (recursivo) e retorna diagnósticos com linha, coluna e o código ofensor.

### Erros e timeouts

A tool nunca lança exceção para o cliente MCP — devolve uma string de erro:

- **Timeout global** (`LLM_TIMEOUT`, padrão 900 s): a execução é abortada com
  mensagem indicando a URL do LLM a verificar.
- **Limite de iterações** (`AGENT_MAX_ITERATIONS`): a resposta sugere estreitar
  a tarefa ou aumentar o limite.
- **Falha de conexão/timeout de uma requisição**: a mensagem sugere conferir se
  o servidor LLM está acessível e, para gerações longas, dividir a tarefa.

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

import os
import threading
from contextlib import nullcontext
from pathlib import Path
from uuid import UUID

from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from langgraph.checkpoint.sqlite import SqliteSaver
from mcp.server.fastmcp import FastMCP

from .agent.graph import create_agent_root
from .agent.llm import get_llm_url
from .tools import set_workspace

def _session_memory_enabled() -> bool:
    value = os.environ.get("SESSION_MEMORY", "false").strip().lower()
    if value not in {"true", "false"}:
        raise ValueError("SESSION_MEMORY must be 'true' or 'false'.")
    return value == "true"


# SESSION_MEMORY is fixed for the lifetime of the server process, so the
# instructions and tool description can state the actual requirement instead
# of a conditional the calling agent has no way to resolve.
SESSION_MEMORY_ENABLED = _session_memory_enabled()

_INSTRUCTIONS = (
    "A local AI agent powered by LM Studio. "
    "Use ask_local_agent to delegate tasks to the local LLM — "
    "it can read/write files, search code, and run shell commands. "
    "Always pass workspace_root: the absolute path of the project the agent should work in. "
) + (
    "Session memory is ENABLED on this server: every ask_local_agent call MUST "
    "include session_id. Generate a UUID v4 yourself for a new conversation and "
    "reuse the same value on follow-up calls so the agent keeps its context."
    if SESSION_MEMORY_ENABLED
    else "Session memory is disabled on this server: omit session_id."
)

mcp = FastMCP("local-agent", instructions=_INSTRUCTIONS)


def _validate_session_id(session_id: str | None) -> str:
    value = (session_id or "").strip()
    if not value:
        raise ValueError(
            "session_id is required: session memory is enabled on this server. "
            "Generate a UUID v4 and reuse it on follow-up calls in this conversation."
        )
    try:
        parsed = UUID(value)
    except ValueError as exc:
        raise ValueError("session_id must be a valid UUID.") from exc
    return str(parsed)


def _checkpoint_path() -> Path:
    configured = os.environ.get("SESSION_MEMORY_DB", "__db__//mcp_agent_checkpoints.sqlite3")
    path = Path(configured).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


_SESSION_ID_DOC = (
    "REQUIRED (session memory is enabled on this server). Generate a UUID v4\n"
    "            for a new conversation and reuse the same value on follow-up calls."
    if SESSION_MEMORY_ENABLED
    else "Not used — session memory is disabled on this server. Omit it."
)

_TOOL_DESCRIPTION = f"""
    Delegate a task to the local AI agent (runs on LM Studio, zero cloud tokens).

    The agent can:
    - Read, create, and edit files
    - List directory contents
    - Search code with regex (grep)
    - Run shell/PowerShell commands

    Args:
        task: Describe what you need done. Be specific — include file paths if relevant.
        workspace_root: Absolute path of the project directory the agent should work in. Required.
        session_id: {_SESSION_ID_DOC}

    Returns:
        The agent's response after completing the task.
    """


@mcp.tool(description=_TOOL_DESCRIPTION)
def ask_local_agent(
    task: str,
    workspace_root: str,
    session_id: str | None = None,
) -> str:
    workspace = (workspace_root or "").strip()
    if not workspace:
        return (
            "Error: workspace_root is required. Pass the absolute path of the "
            "project directory the agent should work in."
        )
    memory_enabled = SESSION_MEMORY_ENABLED
    try:
        normalized_session_id = (
            _validate_session_id(session_id) if memory_enabled else None
        )
    except ValueError as e:
        return f"Error: {e}"

    max_iter = int(os.environ.get("AGENT_MAX_ITERATIONS", "10"))
    # Ceiling for the WHOLE agent run (several LLM round-trips + tool calls).
    # Must be comfortably larger than LLM_REQUEST_TIMEOUT (one round-trip).
    llm_timeout = int(os.environ.get("LLM_TIMEOUT", "900"))

    # langgraph invoke has no native timeout — run it in a daemon thread and
    # join with a timeout. Never use a `with ThreadPoolExecutor` here: leaving
    # the block joins the worker, so a hung LLM/tool call would deadlock this
    # MCP request forever even after the timeout fired.
    outcome: dict = {}

    def _invoke() -> None:
        # ContextVars don't cross threads — set the workspace again in this
        # thread so the filesystem/shell tools resolve against the right root.
        set_workspace(workspace)
        try:
            saver_context = (
                SqliteSaver.from_conn_string(str(_checkpoint_path()))
                if memory_enabled
                else nullcontext(None)
            )
            with saver_context as checkpointer:
                agent = create_agent_root(workspace, checkpointer=checkpointer)
                config = {"recursion_limit": max_iter * 3}
                if normalized_session_id is not None:
                    config["configurable"] = {
                        "thread_id": normalized_session_id,
                    }
                outcome["result"] = agent.invoke(
                    {"messages": [HumanMessage(content=task)]},
                    config=config,
                )
        except BaseException as e:
            outcome["error"] = e

    worker = threading.Thread(target=_invoke, daemon=True, name="local-agent-invoke")
    worker.start()
    worker.join(timeout=llm_timeout)

    if worker.is_alive():
        return (
            f"The local agent timed out after {llm_timeout}s. "
            f"The LLM (LM Studio) may be unreachable or slow. "
            f"Check that {get_llm_url()} is accessible, or raise LLM_TIMEOUT."
        )

    error = outcome.get("error")
    if isinstance(error, GraphRecursionError):
        return (
            f"The local agent hit its step limit ({max_iter} iterations) before "
            f"finishing. Try a narrower task or raise AGENT_MAX_ITERATIONS."
        )
    if error is not None:
        msg = f"Local agent failed: {type(error).__name__}: {error}"
        err_name = type(error).__name__
        if "Connection" in err_name or "Timeout" in err_name:
            msg += (
                f" — check that LM Studio is running and reachable at "
                f"{get_llm_url()}. Long single-file generations can also drop "
                f"the connection: retry with a smaller task (skeleton first, "
                f"then append sections)."
            )
        return msg

    result = outcome["result"]
    last = result["messages"][-1]
    content = getattr(last, "content", last)
    if isinstance(content, list):
        # Message content can be a list of segments; keep only the text parts.
        content = "".join(
            seg if isinstance(seg, str) else seg.get("text", "")
            for seg in content
        )
    return content if isinstance(content, str) else str(content)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

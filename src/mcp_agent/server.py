import os
import threading

from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from mcp.server.fastmcp import FastMCP

from .agent.graph import create_agent_root
from .agent.llm import get_llm_url
from .tools import set_workspace

mcp = FastMCP(
    "local-agent",
    instructions=(
        "A local AI agent powered by LM Studio. "
        "Use ask_local_agent to delegate tasks to the local LLM — "
        "it can read/write files, search code, and run shell commands. "
        "Always pass workspace_root: the absolute path of the project the agent should work in."
    ),
)


@mcp.tool()
def ask_local_agent(task: str, workspace_root: str) -> str:
    """
    Delegate a task to the local AI agent (runs on LM Studio, zero cloud tokens).

    The agent can:
    - Read, create, and edit files
    - List directory contents
    - Search code with regex (grep)
    - Run shell/PowerShell commands

    Args:
        task: Describe what you need done. Be specific — include file paths if relevant.
        workspace_root: Absolute path of the project directory the agent should work in. Required.

    Returns:
        The agent's response after completing the task.
    """
    workspace = (workspace_root or "").strip()
    if not workspace:
        return (
            "Error: workspace_root is required. Pass the absolute path of the "
            "project directory the agent should work in."
        )
    max_iter = int(os.environ.get("AGENT_MAX_ITERATIONS", "10"))
    # Ceiling for the WHOLE agent run (several LLM round-trips + tool calls).
    # Must be comfortably larger than LLM_REQUEST_TIMEOUT (one round-trip).
    llm_timeout = int(os.environ.get("LLM_TIMEOUT", "900"))

    try:
        agent = create_agent_root(workspace)
    except Exception as e:
        return f"Local agent failed to start: {type(e).__name__}: {e}"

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
            outcome["result"] = agent.invoke(
                {"messages": [HumanMessage(content=task)]},
                config={"recursion_limit": max_iter * 3},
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

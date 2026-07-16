from langchain.agents import create_agent

from .llm import get_llm
from ..tools.fs_tools import read_file, create_file, edit_file, list_files
from ..tools.grep_tools import grep
from ..tools.shell_tools import run_shell
from ..tools.diagnostics_tools import check_syntax

ALL_TOOLS = [read_file, create_file, edit_file, list_files, grep, run_shell, check_syntax]


def create_agent_root(workspace_root: str, checkpointer=None):
    llm = get_llm()
    system_prompt = (
        f"You are a precise assistant for code exploration and editing, with "
        f"access to filesystem and shell tools.\n"
        f"Working directory: {workspace_root}\n"
        f"\n"
        f"Rules:\n"
        f"- Use relative paths when possible; they resolve against the working directory.\n"
        f"- Investigate with the tools before answering — never guess.\n"
        f"- State only facts you verified by reading the actual file or running a "
        f"tool. Never invent file names, paths, or file contents.\n"
        f"- Read a file before editing it; prefer read-only exploration before "
        f"making any changes.\n"
        f"- File tools return diagnostics on write. Use them to confirm the "
        f"operation. If diagnostics look off (wrong line count, unexpected "
        f"delta), re-read the file to investigate.\n"
        f"- NEVER generate a long file in a single create_file call. For any "
        f"file longer than ~80 lines: create_file with the first section only, "
        f"then append the remaining sections one at a time using "
        f"edit_file(path, old_text=\"\", new_text=<next section>). Several "
        f"small writes are far more reliable than one giant write.\n"
        f"- When describing project structure, use the exact paths returned by "
        f"list_files. Do not redraw them into a tree from memory.\n"
        f"- If a tool fails or returns unexpected output, report the exact error "
        f"message and what you attempted. Do not retry or guess at alternatives — "
        f"your orchestrator will decide the next step.\n"
        f"- Be thorough and complete, yet factual and free of filler.\n"
        f"- After creating or editing a file, run check_syntax on it and fix any "
        f"errors before finishing.\n"
        f"- When finished, give a clear summary of what you did or found."
    )
    # langgraph >=1.0 uses `prompt` (replaces deprecated `state_modifier`)
    return create_agent(
        llm,
        ALL_TOOLS,
        system_prompt=system_prompt,
        checkpointer=checkpointer,
    )

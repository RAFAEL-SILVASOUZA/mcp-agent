import os
from contextvars import ContextVar
from pathlib import Path

# Directories skipped by both list_files and grep, kept here so the two tools
# never drift apart in what they ignore.
SKIP_DIRS = {
    ".git", "__pycache__", "node_modules",
    ".venv", "venv", "dist", "build", ".next",
}

# Per-call workspace root. A ContextVar (not a plain module global) keeps
# concurrent ask_local_agent invocations isolated — a shared global would let
# one call silently overwrite another call's workspace.
_workspace_root: ContextVar[str] = ContextVar("workspace_root", default="")


def set_workspace(path: str) -> None:
    _workspace_root.set(path)


def get_workspace() -> str:
    # workspace_root is supplied per-call via the ask_local_agent tool argument
    # (and propagated here through set_workspace). Falling back to cwd only
    # covers misuse or direct programmatic calls; the MCP path always sets it.
    return _workspace_root.get() or os.getcwd()


def resolve_path(path: str) -> Path:
    """Resolve a path against the workspace root when it is relative."""
    p = Path(path)
    if not p.is_absolute():
        p = Path(get_workspace()) / p
    return p.resolve()

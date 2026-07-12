"""Entry point for `python -m mcp_agent`.

Ensures the runtime dependencies are installed into the current Python
interpreter, then starts the MCP server. This lets the server boot straight
from a fresh `git clone` — no manual `pip install` step needed.

All bootstrap output goes to stderr; stdout is reserved for the MCP stdio
protocol and must stay clean.
"""
import importlib
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Modules the server imports at startup. If all three resolve, we assume the
# dependency set is satisfied and skip the install step.
_REQUIRED_IMPORTS = ("langgraph", "langchain_openai", "mcp")

# Fallback if pyproject.toml cannot be read. Keep in sync with pyproject.
_FALLBACK_DEPS = [
    "mcp[cli]>=1.9.0",
    "langchain>=0.3.0",
    "langchain-openai>=0.3.0",
    "langgraph>=0.2.0",
    "langgraph-checkpoint-sqlite>=2.0.0",
]


def _read_dependencies() -> list[str]:
    try:
        import tomllib
        with open(_REPO_ROOT / "pyproject.toml", "rb") as f:
            return tomllib.load(f)["project"]["dependencies"]
    except Exception:
        return _FALLBACK_DEPS


def _missing_imports() -> list[str]:
    missing: list[str] = []
    for name in _REQUIRED_IMPORTS:
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)
    return missing


def _ensure_dependencies() -> None:
    if not _missing_imports():
        return

    deps = _read_dependencies()
    print(
        f"[mcp-agent] First run: installing dependencies into {sys.executable}",
        file=sys.stderr,
    )
    print(f"[mcp-agent] {' '.join(deps)}", file=sys.stderr)
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", *deps],
        stdout=sys.stderr,  # keep stdout clean — it carries the MCP protocol
        stderr=sys.stderr,
    )
    if result.returncode != 0:
        sys.exit(
            "[mcp-agent] Dependency installation failed. Install them manually with:\n"
            f"  {sys.executable} -m pip install {' '.join(deps)}"
        )

    # Newly installed packages land in a site-packages dir that Python may have
    # already scanned; clear the import caches so the next import sees them.
    importlib.invalidate_caches()

    still_missing = _missing_imports()
    if still_missing:
        sys.exit(
            "[mcp-agent] Dependencies were installed but still cannot be "
            f"imported: {', '.join(still_missing)}"
        )


def main() -> None:
    _ensure_dependencies()
    # Imported only after deps are guaranteed — these modules pull in langchain.
    from mcp_agent.server import main as run_server
    run_server()


if __name__ == "__main__":
    main()

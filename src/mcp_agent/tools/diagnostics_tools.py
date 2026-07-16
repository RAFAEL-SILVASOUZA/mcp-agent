import ast
import json
import tomllib
from pathlib import Path
from langchain_core.tools import tool
from . import resolve_path, SKIP_DIRS

# Same file-size cap as grep — scanning huge files is slow and pointless.
_MAX_FILE_BYTES = 2_000_000

# Cap total output so diagnostics cannot blow up the LLM context.
_MAX_OUTPUT_CHARS = 20_000

# Extensions with native stdlib checkers.
_CHECKABLE = {".py", ".json", ".toml"}


def _check_py(source: str, file_path: Path) -> list[str]:
    """Return syntax-error lines for a Python file."""
    try:
        ast.parse(source, filename=str(file_path))
        return []
    except SyntaxError as e:
        if e.lineno is None:
            # Errors without a line number (e.g. null bytes) cannot be
            # mapped to a specific line — re-raise so _check_single marks
            # the file as unchecked rather than a syntax error.
            raise ValueError(str(e)) from e
        line_text = ""
        try:
            lines = source.splitlines()
            if 1 <= e.lineno <= len(lines):
                line_text = lines[e.lineno - 1]
        except Exception:
            pass
        col = f", col {e.offset}" if e.offset else ""
        return [f"{file_path}:{e.lineno}{col}: {e.msg}\n  {line_text}"]


def _check_json(source: str, file_path: Path) -> list[str]:
    """Return syntax-error lines for a JSON file."""
    try:
        json.loads(source)
        return []
    except json.JSONDecodeError as e:
        line_text = ""
        try:
            lines = source.splitlines()
            if 1 <= e.lineno <= len(lines):
                line_text = lines[e.lineno - 1]
        except Exception:
            pass
        return [f"{file_path}:{e.lineno}, col {e.colno}: {e.msg}\n  {line_text}"]


def _check_toml(source: str, file_path: Path) -> list[str]:
    """Return syntax-error lines for a TOML file."""
    try:
        tomllib.loads(source)
        return []
    except tomllib.TOMLDecodeError as e:
        line_text = ""
        try:
            lines = source.splitlines()
            if 1 <= e.lineno <= len(lines):
                line_text = lines[e.lineno - 1]
        except Exception:
            pass
        return [f"{file_path}:{e.lineno}, col {e.colno}: {e.msg}\n  {line_text}"]


def _check_single(file_path: Path) -> tuple[str, list[str]]:
    """Check a single file. Returns (status, diagnostics).

    status is one of:
      "ok"        – file was parsed and is syntactically valid.
      "error"     – file was parsed and has syntax errors.
      "unchecked" – file could not be parsed (too large, unreadable, unsupported
                    extension, or unexpected exception inside the checker).
    """
    ext = file_path.suffix.lower()
    if ext not in _CHECKABLE:
        return "unchecked", [
            f"{file_path}: no native checker for {ext} files. "
            f"Use run_shell with the language-specific linter (e.g. pylint, eslint)."
        ]
    try:
        if file_path.stat().st_size > _MAX_FILE_BYTES:
            return "unchecked", [
                f"{file_path}: skipped (file too large, > {_MAX_FILE_BYTES:,} bytes)"
            ]
        source = file_path.read_text(encoding="utf-8")
    except Exception as e:
        return "unchecked", [f"{file_path}: could not read file – {e}"]

    checker = {".py": _check_py, ".json": _check_json, ".toml": _check_toml}[ext]
    try:
        diag = checker(source, file_path)
    except Exception as e:
        return "unchecked", [f"{file_path}: checker failed – {type(e).__name__}: {e}"]
    if diag:
        return "error", diag
    return "ok", []


def _walk_checkable(dir_path: Path) -> list[Path]:
    """Recursively collect checkable files, skipping SKIP_DIRS and symlinks."""
    files: list[Path] = []

    def _walk(p: Path) -> None:
        try:
            entries = sorted(p.iterdir())
        except OSError:
            return
        for entry in entries:
            if entry.name in SKIP_DIRS or entry.is_symlink():
                continue
            if entry.is_dir():
                _walk(entry)
            elif entry.is_file() and entry.suffix.lower() in _CHECKABLE:
                files.append(entry)

    _walk(dir_path)
    return files


def _truncate(text: str) -> str:
    if len(text) <= _MAX_OUTPUT_CHARS:
        return text
    return (
        text[:_MAX_OUTPUT_CHARS]
        + f"\n\n[truncated: output was {len(text)} chars, showing the first {_MAX_OUTPUT_CHARS}]"
    )


@tool
def check_syntax(path: str = ".") -> str:
    """Check syntax of .py, .json, and .toml files. Path can be a single file or a directory (checked recursively). Returns line-level diagnostics for every error found."""
    try:
        target = resolve_path(path)
    except Exception as e:
        return f"Error resolving path: {e}"

    if not target.exists():
        return f"Error: {path} does not exist."

    if target.is_file():
        status, diagnostics = _check_single(target)
        if status == "unchecked":
            return _truncate("\n".join(diagnostics))
        if status == "error":
            return _truncate("Syntax errors:\n" + "\n".join(diagnostics))
        return f"{target}: syntax OK"

    # Directory: collect and check all checkable files.
    files = _walk_checkable(target)
    if not files:
        return f"No checkable files (.py, .json, .toml) found in {path}."

    syntax_errors: list[str] = []
    unchecked_notes: list[str] = []
    checked = 0
    with_errors = 0

    for f in files:
        status, diag = _check_single(f)
        if status == "unchecked":
            unchecked_notes.extend(diag)
            continue
        checked += 1
        if status == "error":
            with_errors += 1
            syntax_errors.extend(diag)

    parts: list[str] = []
    header = f"Checked {checked} file(s) in {path}: {with_errors} with error(s)."
    parts.append(header)

    if unchecked_notes:
        parts.append(
            f"{len(unchecked_notes)} file(s) could not be checked (not verified):\n"
            + "\n".join(unchecked_notes)
        )

    if syntax_errors:
        parts.append("Syntax errors:\n" + "\n".join(syntax_errors))

    if not unchecked_notes and not syntax_errors:
        parts[-1] += " All checked files are syntactically valid."

    return _truncate("\n\n".join(parts))

import fnmatch
import re
from pathlib import Path
from langchain_core.tools import tool
from . import resolve_path, SKIP_DIRS

# Skip huge files (bundles, lockfiles, binaries) — scanning them is slow and
# their matches are rarely what the agent wants.
_MAX_FILE_BYTES = 2_000_000


@tool
def grep(pattern: str, path: str = ".", glob_filter: str = "", case_insensitive: bool = False, max_results: int = 50) -> str:
    """
    Search for a regex pattern across files.
    - path: directory or file to search (relative to workspace or absolute)
    - glob_filter: optional filename filter like '*.py' or '*.ts'
    - case_insensitive: ignore case when matching
    - max_results: cap results at this number
    Returns matching lines with file path and line number.
    """
    try:
        base = resolve_path(path)
        flags = re.IGNORECASE if case_insensitive else 0
        regex = re.compile(pattern, flags)
        results: list[str] = []

        def _search_file(file_path: Path) -> None:
            if max_results and len(results) >= max_results:
                return
            if glob_filter and not fnmatch.fnmatch(file_path.name, glob_filter):
                return
            try:
                if file_path.stat().st_size > _MAX_FILE_BYTES:
                    return
                text = file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                return
            for i, line in enumerate(text.splitlines(), 1):
                if max_results and len(results) >= max_results:
                    return
                if regex.search(line):
                    rel = file_path.relative_to(base) if base.is_dir() else file_path
                    results.append(f"{rel}:{i}: {line.strip()}")

        def _search_dir(dir_path: Path) -> None:
            if max_results and len(results) >= max_results:
                return
            try:
                for entry in sorted(dir_path.iterdir()):
                    # Symlinks/junctions can form cycles → infinite recursion.
                    if entry.name in SKIP_DIRS or entry.is_symlink():
                        continue
                    if entry.is_dir():
                        _search_dir(entry)
                    elif entry.is_file():
                        _search_file(entry)
            except OSError:
                pass

        if base.is_file():
            _search_file(base)
        else:
            _search_dir(base)

        if not results:
            return f"No matches for '{pattern}' in {path}"
        header = f"Found {len(results)} match(es) for '{pattern}':\n"
        return header + "\n".join(results)
    except re.error as e:
        return f"Invalid regex pattern: {e}"
    except Exception as e:
        return f"Error during grep: {e}"

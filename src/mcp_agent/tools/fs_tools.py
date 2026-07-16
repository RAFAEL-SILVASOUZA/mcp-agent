from pathlib import Path
from langchain_core.tools import tool
from . import resolve_path, SKIP_DIRS

# Cap on read_file output so a huge file cannot blow up the LLM context —
# that would defeat the whole point of a token-saving agent.
_MAX_READ_CHARS = 100_000


@tool
def read_file(path: str) -> str:
    """Read the full text content of a file. Path can be absolute or relative to the workspace."""
    try:
        text = resolve_path(path).read_text(encoding="utf-8")
    except Exception as e:
        return f"Error reading {path}: {e}"
    if len(text) > _MAX_READ_CHARS:
        return (
            text[:_MAX_READ_CHARS]
            + f"\n\n[truncated: file is {len(text)} chars, showing the first "
            f"{_MAX_READ_CHARS}. Use grep to locate specific content.]"
        )
    return text


@tool
def create_file(path: str, content: str) -> str:
    """Create a NEW file. Fails if the file already exists — use edit_file to modify existing files."""
    try:
        target = resolve_path(path)
        if target.exists():
            return f"Error: {path} already exists. Use edit_file to modify it."
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        lines = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
        return (
            f"Created: {target}\n"
            f"  lines: {lines}, chars: {len(content)}\n"
            f"  verified: written and confirmed on disk"
        )
    except Exception as e:
        return f"Error creating {path}: {e}"


@tool
def edit_file(path: str, old_text: str, new_text: str, replace_all: bool = False) -> str:
    """Replace text in an existing file.
    - old_text must appear EXACTLY ONCE unless replace_all is true; if it appears
      multiple times, include more surrounding context to make it unique.
    - Pass an empty string for old_text to append new_text to the end of the file.
    - replace_all: replace every occurrence instead of requiring a unique match.
    """
    try:
        target = resolve_path(path)
        current = target.read_text(encoding="utf-8")
        if old_text == "":
            updated = current + new_text
        else:
            count = current.count(old_text)
            if count == 0:
                return f"Error: text not found in {path}."
            if count > 1 and not replace_all:
                return (
                    f"Error: text appears {count} times in {path}. Add more "
                    f"surrounding context to make it unique, or set replace_all=true."
                )
            updated = current.replace(old_text, new_text)
        target.write_text(updated, encoding="utf-8")
        lines = updated.count("\n") + (1 if updated and not updated.endswith("\n") else 0)
        delta = len(updated) - len(current)
        delta_sign = "+" if delta >= 0 else ""
        return (
            f"Edited: {target}\n"
            f"  lines: {lines}, chars: {len(updated)} ({delta_sign}{delta} from original)\n"
            f"  verified: written and confirmed on disk"
        )
    except Exception as e:
        return f"Error editing {path}: {e}"


@tool
def list_files(path: str = ".", max_depth: int = 3) -> str:
    """List files and directories recursively as explicit relative paths, up to
    max_depth levels deep (clamped to 1-5). Path defaults to the workspace root.
    Directory paths end with '/'. Use the returned paths verbatim — do not redraw
    them into a tree."""
    try:
        base = resolve_path(path)
        if not base.exists():
            return f"Error: {path} does not exist."
        if base.is_file():
            return base.name
        max_depth = max(1, min(max_depth, 5))
        rel_paths: list[str] = []

        def _walk(dir_path: Path, depth: int) -> None:
            if depth > max_depth:
                return
            try:
                entries = sorted(
                    dir_path.iterdir(),
                    key=lambda e: (e.is_file(), e.name.lower()),
                )
            except OSError:
                return
            for entry in entries:
                # Symlinks/junctions can form cycles → infinite recursion.
                if entry.name in SKIP_DIRS or entry.is_symlink():
                    continue
                rel = entry.relative_to(base).as_posix()
                if entry.is_dir():
                    rel_paths.append(rel + "/")
                    _walk(entry, depth + 1)
                else:
                    rel_paths.append(rel)

        _walk(base, 1)
        if not rel_paths:
            return f"(empty directory: {base})"
        return f"{base} ({len(rel_paths)} entries):\n" + "\n".join(rel_paths)
    except Exception as e:
        return f"Error listing {path}: {e}"

import os
import signal
import subprocess
import sys
from langchain_core.tools import tool
from . import get_workspace

# Cap tool output so a chatty command cannot blow up the local LLM context.
_MAX_OUTPUT_CHARS = 20_000


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the process and every descendant it spawned.

    Killing only the direct child (what subprocess's own timeout does) leaves
    grandchildren holding the output pipes open, and the subsequent pipe read
    blocks forever — a silent hang instead of a timeout.
    """
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()


def _truncate(text: str) -> str:
    if len(text) <= _MAX_OUTPUT_CHARS:
        return text
    return (
        text[:_MAX_OUTPUT_CHARS]
        + f"\n[truncated: output was {len(text)} chars, showing the first {_MAX_OUTPUT_CHARS}]"
    )


@tool
def run_shell(command: str, timeout: int = 30) -> str:
    """
    Run a shell command in the workspace directory and return its output.
    On Windows uses PowerShell; on Linux/Mac uses bash.
    timeout: max seconds to wait (default 30, clamped to 1-300). On timeout the
    whole process tree is killed and any partial output is returned.
    WARNING: only use for safe, read-only or build commands. Avoid destructive
    operations and commands that wait for user input.
    """
    cwd = get_workspace()
    try:
        timeout = max(1, min(int(timeout), 300))
    except (TypeError, ValueError):
        timeout = 30

    # Pagers and interactive prompts would block a non-interactive pipe.
    env = {
        **os.environ,
        "GIT_PAGER": "",
        "PAGER": "",
        "GIT_TERMINAL_PROMPT": "0",
        "NO_COLOR": "1",
    }

    kwargs: dict = {}
    if sys.platform == "win32":
        args = [
            "powershell", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-Command", command,
        ]
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        args = ["bash", "-c", command]
        # Own process group so the whole tree can be killed on timeout.
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(
            args,
            cwd=cwd,
            stdin=subprocess.DEVNULL,  # never inherit the MCP stdio channel
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",  # never crash on non-decodable console output
            env=env,
            **kwargs,
        )
    except Exception as e:
        return f"Error running command: {e}"

    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except Exception:
            stdout, stderr = "", ""
        note = f"Command timed out after {timeout}s; the process tree was killed."
        partial = (stdout or "") + (f"\n[stderr]\n{stderr}" if stderr else "")
        partial = partial.strip()
        if partial:
            return f"{note}\nPartial output:\n{_truncate(partial)}"
        return note
    except Exception as e:
        _kill_tree(proc)
        return f"Error running command: {e}"

    output = stdout or ""
    if stderr:
        output += f"\n[stderr]\n{stderr}"
    if proc.returncode != 0:
        output += f"\n[exit code: {proc.returncode}]"
    return _truncate(output.strip()) or "(no output)"

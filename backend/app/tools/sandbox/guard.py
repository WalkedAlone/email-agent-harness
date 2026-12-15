"""Lightweight reference terminal guard (migrated from the assignment sandbox).

This keeps the allow-list, timeout and output-limit ideas without course data
mounting. Production must run commands in a dedicated container sandbox.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

ALLOWED_PROGRAMS = (
    "python3",
    "python",
    "cat",
    "head",
    "tail",
    "grep",
    "wc",
    "sort",
    "uniq",
    "cut",
    "sed",
    "awk",
    "tr",
    "ls",
    "find",
    "jq",
    "diff",
    "date",
    "seq",
    "mkdir",
)
SHELL_BUILTINS = ("cd", "echo", "printf", "pwd", "read", "test", "[", "true", "false")
MAX_OUTPUT_BYTES = 4_000_000
_KEYWORDS = {"if", "then", "elif", "else", "fi", "while", "until", "do", "done", "!", "{", "}"}


@dataclass
class TerminalResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    timed_out: bool = False
    rejected: bool = False
    reason: str = ""


def _simple_commands(cmd: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    quote = ""
    i = 0
    while i < len(cmd):
        c = cmd[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\":
            c = cmd[i : i + 2]
        elif c == "`" or cmd.startswith(("$(", "$'"), i):
            raise ValueError("command substitution and $'...' are not supported")
        elif quote == '"':
            quote = "" if c == '"' else quote
        elif c in "'\"":
            quote = c
        elif cmd.startswith("<<", i):
            raise ValueError("here-documents are not supported")
        elif c in "|;()\n" or (c == "&" and cmd[i - 1 : i] not in ("<", ">") and cmd[i + 1 : i + 2] != ">"):
            parts.append("".join(current))
            current = []
            c = " "
        current.append(c)
        i += len(c)
    if quote:
        raise ValueError("unbalanced quote")
    parts.append("".join(current))
    return parts


def _program(simple_command: str) -> str | None:
    words = shlex.split(simple_command)
    while words:
        word = words.pop(0)
        if word == "for":
            return None
        if re.match(r"\d*[<>]|&>", word):
            if word[-1] in "<>&":
                words = words[1:]
        elif word not in _KEYWORDS:
            return word
    return None


def check_command(cmd: str) -> str:
    allowed = ALLOWED_PROGRAMS + SHELL_BUILTINS
    try:
        programs = [_program(part) for part in _simple_commands(cmd)]
    except ValueError as exc:
        return f"Command rejected: {exc}."
    for program in programs:
        if program is not None and program not in allowed:
            return (
                f"Command rejected: {program!r} is not an allowed program. "
                f"Allowed: {', '.join(allowed)}."
            )
    if not any(programs):
        return "Command rejected: it contains no program to run."
    return ""


def _shell() -> str | None:
    for candidate in ("/bin/bash", "/bin/sh"):
        if os.path.exists(candidate):
            return candidate
    return shutil.which("bash")


def run_terminal(
    cmd: str,
    *,
    workspace: str | Path | None = None,
    timeout: float = 10.0,
) -> TerminalResult:
    reason = check_command(cmd)
    if reason:
        return TerminalResult(rejected=True, reason=reason)
    shell = _shell()
    if shell is None:
        return TerminalResult(rejected=True, reason="No supported shell is available.")
    ws = Path(workspace).resolve() if workspace else Path(tempfile.mkdtemp(prefix="harness_ws_"))
    ws.mkdir(parents=True, exist_ok=True)
    safe_env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(ws),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }
    try:
        completed = subprocess.run(
            [shell, "-c", cmd],
            cwd=ws,
            env=safe_env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
        stderr = (exc.stderr or b"").decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
        return TerminalResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=None,
            timed_out=True,
            reason=f"Command timed out after {timeout}s.",
        )
    stdout = completed.stdout.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
    stderr = completed.stderr.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
    return TerminalResult(stdout=stdout, stderr=stderr, exit_code=completed.returncode)

"""Running external commands.

Output is decoded here rather than by subprocess's text mode, because text mode turns
every \\r\\n into \\n. A diff of a file with CRLF line endings would then no longer apply.
Bytes that are not UTF-8 survive as surrogate escapes, so write_output and read_output
round-trip any command output exactly.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ENCODING = "utf-8"
ERRORS = "surrogateescape"


def decode(data: bytes) -> str:
    return data.decode(ENCODING, ERRORS)


def encode(text: str) -> bytes:
    return text.encode(ENCODING, ERRORS)


def sh(
    *args: str | Path,
    cwd: Path | None = None,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [str(a) for a in args],
        cwd=cwd,
        capture_output=True,
        input=None if input is None else encode(input),
        timeout=timeout,
        check=False,
    )
    result = subprocess.CompletedProcess(proc.args, proc.returncode, decode(proc.stdout), decode(proc.stderr))
    if check:
        result.check_returncode()
    return result


def git_ok(*args: str, cwd: Path) -> bool:
    return sh("git", *args, cwd=cwd, check=False).returncode == 0


def write_output(path: Path, text: str) -> None:
    """Write command output, such as a diff, byte for byte."""
    path.write_bytes(encode(text))


def read_output(path: Path) -> bytes:
    """Read a file written by write_output, byte for byte, to pass to a command."""
    return path.read_bytes()

"""Running external commands."""

from __future__ import annotations

import subprocess
from pathlib import Path


def sh(
    *args: str | Path,
    cwd: Path | None = None,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(a) for a in args],
        cwd=cwd,
        check=check,
        text=True,
        capture_output=True,
        input=input,
        timeout=timeout,
    )


def git_ok(*args: str, cwd: Path) -> bool:
    return sh("git", *args, cwd=cwd, check=False).returncode == 0

"""Running the unmodified Claude Code CLI headless in Docker, on the subscription.

The subscription token comes from TOKEN_FILE and reaches the container through an env
file that only the owner can read, never through the command line. An API key is never
used: a present ANTHROPIC_API_KEY would win over the subscription in -p mode, so any
call refuses to start while one is set.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from proving_ground.config import AGENT_IMAGE, TOKEN_FILE


class ApiKeySetError(RuntimeError):
    pass


@contextmanager
def token_env_file() -> Iterator[Path]:
    if os.environ.get("ANTHROPIC_API_KEY"):
        raise ApiKeySetError("ANTHROPIC_API_KEY is set. Runs use the subscription only; unset it first.")
    token = TOKEN_FILE.read_text().strip()
    folder = Path(tempfile.mkdtemp(prefix="pg-env-"))  # created with mode 700
    path = folder / "env"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(f"CLAUDE_CODE_OAUTH_TOKEN={token}\n")
        yield path
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def run_claude(
    claude_args: list[str],
    prompt: str,
    *,
    mounts: dict[Path, str] | None = None,
    timeout: float = 1800,
) -> subprocess.CompletedProcess[str]:
    """Run `claude -p <claude_args>` in the agent image with the prompt on stdin."""
    with token_env_file() as env_file:
        cmd = ["nice", "-n", "10", "docker", "run", "--rm", "-i", "--env-file", str(env_file)]
        for host, container in (mounts or {}).items():
            cmd += ["-v", f"{host}:{container}"]
        cmd += [AGENT_IMAGE, "claude", "-p", *claude_args]
        return subprocess.run(cmd, check=False, input=prompt, text=True, capture_output=True, timeout=timeout)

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

from proving_ground.config import (
    AGENT_IMAGE,
    EGRESS_PROXY_IMAGE,
    EGRESS_PROXY_NAME,
    INTERNAL_NETWORK,
    NETWORK_MODES,
    TOKEN_FILE,
)
from proving_ground.shell import sh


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


def ensure_egress_proxy() -> None:
    """Start the allowlist proxy and the internal network if they are not running."""
    if sh("docker", "network", "inspect", INTERNAL_NETWORK, check=False).returncode != 0:
        sh("docker", "network", "create", "--internal", INTERNAL_NETWORK)
    running = sh("docker", "inspect", "-f", "{{.State.Running}}", EGRESS_PROXY_NAME, check=False)
    if running.stdout.strip() == "true":
        return
    sh("docker", "rm", "-f", EGRESS_PROXY_NAME, check=False)
    sh("docker", "run", "-d", "--name", EGRESS_PROXY_NAME, "--network", "bridge", EGRESS_PROXY_IMAGE)
    sh("docker", "network", "connect", INTERNAL_NETWORK, EGRESS_PROXY_NAME)


def network_args(mode: str) -> list[str]:
    if mode not in NETWORK_MODES:
        raise ValueError(f"unknown network mode {mode!r}")
    if mode == "open":
        return []
    ensure_egress_proxy()
    proxy = f"http://{EGRESS_PROXY_NAME}:8888"
    return [
        "--network", INTERNAL_NETWORK,
        "-e", f"HTTPS_PROXY={proxy}", "-e", f"HTTP_PROXY={proxy}",
        "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
    ]  # fmt: skip


def run_claude(
    claude_args: list[str],
    prompt: str,
    *,
    mounts: dict[Path, str] | None = None,
    timeout: float = 1800,
    network: str = "open",
    image: str = AGENT_IMAGE,
) -> subprocess.CompletedProcess[str]:
    """Run `claude -p <claude_args>` in an agent image with the prompt on stdin."""
    with token_env_file() as env_file:
        cmd = ["nice", "-n", "10", "docker", "run", "--rm", "-i", "--env-file", str(env_file), *network_args(network)]
        for host, container in (mounts or {}).items():
            cmd += ["-v", f"{host}:{container}"]
        cmd += [image, "claude", "-p", *claude_args]
        return subprocess.run(cmd, check=False, input=prompt, text=True, capture_output=True, timeout=timeout)

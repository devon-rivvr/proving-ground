# Agent image: the Claude Code CLI (unmodified, pinned) plus what black's tests need.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates git ripgrep \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "click>=8.0.0" "mypy-extensions>=0.4.3" "packaging>=22.0" "pathspec>=1.0.0" \
    "platformdirs>=2" "pytokens~=0.4.0" "aiohttp>=3.10" "pytest>=7.4.3" "pytest-xdist>=3.0.2"
RUN useradd --create-home --shell /bin/bash agent
USER agent
RUN git config --global --add safe.directory "*"
ARG CLAUDE_CODE_VERSION=2.1.336
RUN curl -fsSL https://claude.ai/install.sh | bash -s ${CLAUDE_CODE_VERSION}
ENV PATH=/home/agent/.local/bin:$PATH \
    PYTHONPATH=/work/src \
    DISABLE_AUTOUPDATER=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /work

# Agent image: the Claude Code CLI (unmodified, pinned) plus what the target's tests need.
# requirements.txt is the same test environment as the test image's. It is installed
# last, so images for different environments share every layer before it.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates git ripgrep \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --shell /bin/bash agent
USER agent
RUN git config --global --add safe.directory "*"
ARG CLAUDE_CODE_VERSION=2.1.336
RUN curl -fsSL https://claude.ai/install.sh | bash -s ${CLAUDE_CODE_VERSION}
USER root
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
USER agent
# Where the package imports from in the workspace: /work/src for black, /work for sqlglot.
ARG AGENT_PYTHONPATH=/work/src
ENV PATH=/home/agent/.local/bin:$PATH \
    PYTHONPATH=${AGENT_PYTHONPATH} \
    DISABLE_AUTOUPDATER=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /work

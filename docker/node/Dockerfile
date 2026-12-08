# Test and agent images for a node target, as two stages over one dependency stage, so
# both images share the layers that install the dependencies and the test browser.
# The build context is the commit's package.json, package-lock.json and .npmrc (empty
# when the commit has none), and playwright-suite.mjs and ts-interface.mjs from this folder;
# NODE_VERSION is the commit's .nvmrc version (proving_ground.env).
#
# The dependencies are installed once, in /opt/deps, from the lockfile, and linked into
# the mounted source tree at run time: a reversed checkout needs no reinstall, and the
# agent's diff never contains node_modules.
ARG NODE_VERSION
FROM node:${NODE_VERSION}-bookworm-slim AS deps
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HUSKY=0 \
    CI=1 \
    NEXT_TELEMETRY_DISABLED=1
# Specs may run git (to list the files of the repository, say) and shell scripts that use
# the tools a CI runner has, so these are part of both images.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl jq \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/deps
COPY package.json package-lock.json .npmrc ./
RUN npm ci --no-audit --no-fund
# The test runner's browser, at the version the lockfile's Playwright expects. Skipped
# when the lockfile has no Playwright.
RUN if [ -x node_modules/.bin/playwright ]; then \
      node_modules/.bin/playwright install --with-deps chromium && chmod -R a+rX "$PLAYWRIGHT_BROWSERS_PATH"; \
    fi
ENV PATH=/opt/deps/node_modules/.bin:$PATH
# A runner for Playwright suites in which one spec file that fails to load costs only its
# own tests (see the script); a target's test command may use it.
COPY playwright-suite.mjs /usr/local/bin/playwright-suite
# What a task's hidden specs use from the code, for statements that state the interface
# (see the script and proving_ground.taskpack.interface).
COPY ts-interface.mjs /usr/local/bin/ts-interface
RUN chmod 755 /usr/local/bin/playwright-suite /usr/local/bin/ts-interface

# The test image: the source tree is mounted at /repo and the results go to /out.
# The tree may be a worktree whose .git points outside the container, or a copy with no
# .git at all, so the suite gets a git index of its own, of the tree as mounted, kept in
# /tmp (GIT_DIR), which leaves the tree as it is. SUITE_ARGS, if set, names the test files
# to run instead of the whole suite (proving_ground.suite.run_suite's `only`).
FROM deps AS test
ARG TEST_COMMAND
ENV TEST_COMMAND=${TEST_COMMAND}
RUN printf '%s\n' '#!/bin/sh' 'set -e' \
      'ln -sfn /opt/deps/node_modules /repo/node_modules' \
      'export GIT_DIR=/tmp/suite-git GIT_WORK_TREE=/repo' \
      'git init -q' 'git add -A' \
      'git -c user.name=suite -c user.email=suite@localhost commit -qm tree' \
      'eval "$TEST_COMMAND ${SUITE_ARGS:-}"' > /usr/local/bin/run-suite \
    && chmod 755 /usr/local/bin/run-suite
WORKDIR /repo
CMD ["/usr/local/bin/run-suite"]

# The agent image: the Claude Code CLI (unmodified, pinned) on the same dependencies.
FROM deps AS agent
RUN apt-get update && apt-get install -y --no-install-recommends ripgrep \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --shell /bin/bash agent
USER agent
RUN git config --global --add safe.directory "*"
ARG CLAUDE_CODE_VERSION=2.1.336
RUN curl -fsSL https://claude.ai/install.sh | bash -s ${CLAUDE_CODE_VERSION}
USER root
# Link the dependencies into the workspace before the CLI starts, as the test image does.
# A read-only /work (the task statement judge mounts one) is left as it is.
RUN printf '#!/bin/sh\nln -sfn /opt/deps/node_modules /work/node_modules 2>/dev/null\nexec "$@"\n' > /usr/local/bin/link-deps \
    && chmod 755 /usr/local/bin/link-deps
USER agent
ENV PATH=/home/agent/.local/bin:$PATH \
    DISABLE_AUTOUPDATER=1
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/link-deps"]

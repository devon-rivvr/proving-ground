"""Reading pull requests and issues with the gh CLI."""

from __future__ import annotations

import json
from typing import Any

from proving_ground.config import Target
from proving_ground.shell import sh


def gh_json(*args: str) -> Any:
    return json.loads(sh("gh", *args).stdout)


def pull_request(repo: str, number: int) -> dict[str, Any]:
    fields = "number,title,mergedAt,mergeCommit,files,closingIssuesReferences,author"
    return gh_json("pr", "view", str(number), "-R", repo, "--json", fields)


def issue(repo: str, number: int) -> dict[str, Any]:
    return gh_json("issue", "view", str(number), "-R", repo, "--json", "number,title,body,createdAt")


def candidates(target: Target, since: str, limit: int = 500) -> list[int]:
    """Merged pull requests since a date that change code and tests and close exactly one issue.

    The issue becomes the task statement, so a pull request without exactly one is skipped.
    """
    prs = gh_json(
        "pr", "list", "-R", target.repo, "--state", "merged",
        "--search", f"merged:>={since}", "--limit", str(limit),
        "--json", "number,files,closingIssuesReferences",
    )  # fmt: skip
    chosen = []
    for pr in prs:
        paths = [f["path"] for f in pr["files"]]
        has_tests = any(p.startswith(target.tests_prefix) for p in paths)
        has_code = any(p.startswith(target.source_prefix) for p in paths)
        if has_tests and has_code and len(pr["closingIssuesReferences"]) == 1:
            chosen.append(pr["number"])
    return sorted(chosen)

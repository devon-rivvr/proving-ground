"""Grade again every e003 trial that failed only because it broke another test.

These trials passed all their FAIL_TO_PASS tests but broke a test that passed before.
Each one is graded again in a fresh workspace, to check the failure is not flaky.

Run from the repository root:

    uv run python experiments/e003-three-models/checks/regrade_broken_other_tests.py OUT.jsonl
"""

import json
import sys
from pathlib import Path

from proving_ground.arena.regrade import regrade_trial
from proving_ground.config import TARGETS

TRIALS = Path("experiments/e003-three-models/trials.jsonl")


def main(out_path: str) -> None:
    target = TARGETS["black-at-merge"]
    rows = [json.loads(line) for line in TRIALS.read_text().splitlines()]
    with open(out_path, "a") as out:
        for row in rows:
            if row["outcome"] == "infra_failure":
                continue
            grade = json.loads((Path(row["run_dir"]) / "record.json").read_text())["grade"]
            if not grade["pass_to_pass_failed"] or grade["fail_to_pass_failed"]:
                continue
            result = regrade_trial(target, row)
            record = {
                "task": row["task"],
                "model": row["model"],
                "trial": row["trial"],
                "orig_p2p": sorted(grade["pass_to_pass_failed"]),
                "new_p2p": sorted(result["pass_to_pass_failed"]),
                "new_f2p_failed": result["fail_to_pass_failed"],
                "resolved": result["resolved"],
            }
            out.write(json.dumps(record) + "\n")
            out.flush()
            same = "same" if record["orig_p2p"] == record["new_p2p"] else "DIFF"
            print(row["task"], row["model"], row["trial"], same, flush=True)


if __name__ == "__main__":
    main(sys.argv[1])

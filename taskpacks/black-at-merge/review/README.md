# Raw review records

The inputs to the fresh-batch review described in the [pack README](../README.md#fresh-batch-review-2026-12-04).
The decisions themselves are in the task files (`spec.review` and `details.stale_issue`).

- `labels-A.json` and `labels-B.json`: the two blind reviewers' labels and reasons, one file per half of the 139 units.
- `settled-1.json` and `settled-2.json`: the settlement of each disagreement with the judge.
  The #5638 note in `settled-2.json` is wrong (see the pack README); the task file has the corrected evidence.
- `stale-check.json`: the hand check of 12 tasks whose repro probe found no difference.

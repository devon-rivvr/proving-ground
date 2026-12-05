# Pre-registration: e005b-rewrite-black

Approved by Devon on 2026-12-05 with e005-rewrite-sqlglot.
This experiment follows the design, analysis, guardrails and stopping rules in [e005-rewrite-sqlglot's pre-registration](../e005-rewrite-sqlglot/preregistration.md), on black-at-merge instead of sqlglot.

- Tasks: all 38 valid black-at-merge tasks that are not fully specified after review and whose issue is not stale (#5271, #5521, #5544, #5646 and #5660 are), less any whose `rewrite-v1` rewrite fails its checks.
- It is the secondary replication: its 95% interval is reported, and it does not decide the hypothesis.
- Planned MDE: 18 points for 38 tasks (sd 0.4, alpha 0.05, power 0.8).

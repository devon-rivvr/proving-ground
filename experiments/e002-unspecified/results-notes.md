# Notes on the results: e002-unspecified

Written by hand; `results.md` and `comparison-with-e001-calibration.md` are generated.

## Changes after the first trial

- `comparison-with-e001-calibration.md` now states how many trials each experiment had settled, and applies the decision rule from the pre-registration to each model in words, with the caveats the pre-registration lists.
  The numbers and intervals are computed exactly as before; only these sentences were added.
- Grading changed for future experiments while e002 was running: it now resets the whole `tests/` directory, where it used to restore only the pull request's test files.
  The running batch had already loaded the old code, so every e002 trial was graded the old way.
  After the batch, `proving-ground arena-regrade e002-unspecified` grades again each trial that edited a test outside its task, and `results.md` reports whether any outcome would change.

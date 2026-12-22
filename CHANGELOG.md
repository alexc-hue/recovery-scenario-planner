# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers
follow [Semantic Versioning](https://semver.org/).

## [1.3.1] - 2026-12-23

No figure, score or ranking changed.

### Fixed

- `engines/schedule/metrics.py` is updated to schedule-health-analyzer 1.3.0, so activity IDs can be
  plain numbers. They stopped the run with "Unknown predecessor id".

## [1.3.0] - 2026-12-22

The recovery figures, the scores and the ranking changed. Re-sequencing still comes first on the
sample, with a smaller recovery.

| | 1.2.6 | 1.3.0 |
|---|---|---|
| Re-sequence: finish, days recovered | 2026-08-18, 15 | 2026-08-26, 7 |
| Fit score: re-sequence | 56.5 | 51.0 |
| Fit score: add resources | 43.3 | 43.3 |
| Fit score: accept the delay | 45.0 | 15.0 |
| Open risk exposure | 38 | 30 |

### Fixed

- Work not yet started could be scheduled before the status date. Fast-tracking placed Functional
  Testing on 2026-07-24 in a report dated 1 August, which more than doubled the days recovered. All
  three options now schedule unstarted work from the status date.
- Fast-tracking left the upstream half of the pair with no successor, so performance testing could
  start before the checks were finished. The sample hid this because both halves take 15 days. With
  35-day checks the tool claimed 25 days recovered instead of 15. What follows the pair now waits for
  both.
- Finishing late was free, so accepting the delay always kept full marks on cost. With the corrected
  dates and risk data the tool would have advised accepting a 30-day delay. A late day now costs $2,400 (0.1% of the
  original budget, an assumption), each option's remaining late days count in its total, and the cost
  component measures that total against the cheapest option.
- The risk uplift for fast-tracking no longer applies to a closed risk.
- The README said the 0.90 SPI floor was a common earned value threshold. It is this repo's own.

### Changed

- The report shows which option comes first at other costs for a late day: accepting the delay up to
  about $100, re-sequencing from $150 to $13,150, adding resources above that.
- `do_nothing`, `add_resources` and `fast_track` take a `status_date`, and `rank_scenarios` a
  `late_day_cost`.
- Sample risk data matches project-controls-reporting-engine 1.3.0: R01, R02 and R05 are closed, and
  R06 covers commissioning as well as installation.
- `engines/risk/metrics.py` is updated to risk-trend-tracker 1.3.0, which stops counting closed risks.
- The README lists one data center practice model, since the second is now archived.

### Removed

- The README's line comparing re-sequencing with crashing in the real recovery, and the matching text
  in the report. The parallel-working method stays.

## [1.2.6] - 2026-12-10

Wording and CI release. No number, score or ranking changed.

### Changed

- The cost line in the console report and README now reads "EAC (original scope)", matching
  project-controls-reporting-engine 1.2.6.
- Limitations now says the do-nothing option is costed at $0, with no time-related cost of finishing
  late, and that crashing is modeled with no added risk exposure.
- CI coverage now measures this repo's own code (`src/` and `planner.py`) instead of `src/` plus the
  vendored engines, which are tested in their source repos. The README says why.

## [1.2.5] - 2026-12-10

Documentation release: README wording only. No code or output changed.

### Fixed

- The README no longer says the chart-style/formatting layer is "shared with the other five repos".
  The chart style is in more repos than that and the formatting helper in fewer, so no count is
  given.
- "What I learned" now says the math came from three other repos, not four.

## [1.2.4] - 2026-12-10

Documentation release: comments and docstrings only. The code's behaviour and every output are
unchanged.

### Changed

- `recommend.py` and `interventions.py` say plainly that the weights, thresholds, percentages and
  costs are assumptions.
- Re-vendored the engines from project-controls-dashboard 1.2.3, risk-trend-tracker 1.2.2 and
  schedule-health-analyzer 1.2.3 (docstrings and comments only).
- `apply_chrome()`'s docstring no longer says it sets gridlines, and the `chart_style.py` header no
  longer gives an out-of-date repo count. The chart core test pins the new fingerprint.
- Tidied comments, docstrings and the benchmark description.

## [1.2.3] - 2026-11-27

Maintenance release. No number changed; only the name of the fictional sample programme.

### Changed

- The fictional sample programme is now the Thornmere LNG Compressor Station Retrofit, the same
  rename as project-controls-reporting-engine 1.2.3. The old sample name matched the name of a real
  gas pipeline project. The console headline, the chart title, the README and
  `assets/before_after_comparison.png` use the new name; the sample data is unchanged.

## [1.2.2] - 2026-11-23

Bug-fix release. The console output and the comparison chart are unchanged on the sample data.

### Fixed

- Fast-track replaced the downstream activity's whole predecessor list with the upstream
  activity's. Any other predecessor of the downstream activity was dropped, so the model could show
  an earlier finish than the logic allows. Now only the upstream-to-downstream link is swapped. This
  never mattered on the sample data, where CM2's only predecessor is CM1, but `FAST_TRACK_PAIRS` is
  meant to be edited.
- Crashing an open 0-day critical milestone made it 1 day long, because of the 1-day crash floor.
  Activities with nothing left to crash are now skipped, and crashing never makes an activity
  longer than it was (a 4.6-day activity near its floor used to become 5 days; it now stays at 4.6).

### Changed

- Re-vendored the engines from schedule-health-analyzer 1.2.2 (`engines/schedule/cpm.py`: blank or
  negative durations and unknown predecessor ids raise clear errors) and project-controls-dashboard
  1.2.2 (`engines/dashboard/metrics.py`: EVM zero guards and status matching;
  `engines/formatting.py`: no `-$0`). `engines/VENDORED.json` records the new source commits.

### Added

- Tests for both fixes. The existing crash-floor test now expects the 4.6-day activity to stay at
  4.6 days.

## [1.2.1] - 2026-11-12

Maintenance release. The tool's output is unchanged.

### Changed

- `pytest>=9.0.3` in `requirements-dev.txt` (was `>=7.0`).
- CI runs the tests on Python 3.11, 3.12, 3.13 and 3.14 (was 3.11 and 3.12).
- CI actions are updated (checkout v7.0.1, setup-python v7.1.0, codecov-action v7.1.1) and pinned
  to commit SHAs, not tags.
- README: the list of related repos is the same in all eight repos now. It names the six toolkit
  tools, then the two data center practice models separately.
- `.gitignore` also covers `.env` files, ruff and coverage caches, build output and editor folders.

## [1.2.0] - 2026-09-28

Performance at larger sizes. Output is unchanged: the console report is byte-identical to the previous release on the sample data and on generated inputs, and the comparison chart renders pixel-identical, so no committed image changed.

### Added

- `benchmarks/size_test.py`, a hand-run size test: generates bigger inputs, runs the tool end to end
  and prints run time and peak memory. Not part of CI or the test suite.
- Measured size-test numbers in the README's Limitations section.

### Changed

- The vendored CPM engine re-copied from schedule-health-analyzer for its single-pass network
  ordering (same order, same results).
- The vendored risk engine re-copied from risk-trend-tracker for its per-risk rewrite (same
  results). 50,000 activities now run in about 19 seconds.

## [1.1.0] - 2026-09-28

Checks and tests only. The tool's output is unchanged.

### Added

- A test that runs `planner.py` end to end on the sample data and checks the README's Result block against what it actually prints, so the README can't drift from the code.
- Regression tests for the code-review fixes already in 1.0.0: the recovery score floored at 0, crash cost billed on the cut actually applied, chained fast-track pairs reading the original predecessors, chart code bugs surfacing instead of being swallowed, and a 4th scenario failing loudly rather than reusing a color.
- `engines/VENDORED.json`, recording the source repo, file and commit each vendored engine came from, plus `scripts/vendored.py` to check the copies.
- A test that fails if a vendored engine is edited here without being re-vendored from its source.
- A CI job, on every push and weekly, that checks the vendored engines against their sources on GitHub.
- A test that pins the chart colors and styling shared across all six toolkit repos.
- ruff linting, run locally from `ruff.toml` and as its own CI job.
- CI now tests on Python 3.11 and 3.12, matching the "Python 3.11+" badge.
- `.gitattributes` keeps line endings consistent (LF) on every OS.

### Changed

- Import ordering in `planner.py`, from the new lint rules. No behaviour change.

## [1.0.0] - 2026-09-13

First tagged release, marking the state of the repo before this changelog started. Models three recovery options (add resources, fast-track, accept the delay) with the vendored CPM engine and ranks them against schedule, cost and risk with a stated decision-rule table. Includes the fixes from code review, a pytest suite and CI.

[1.2.6]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.5...v1.2.6
[1.2.5]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.4...v1.2.5
[1.2.4]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.3...v1.2.4
[1.2.3]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/alexc-hue/recovery-scenario-planner/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/alexc-hue/recovery-scenario-planner/releases/tag/v1.0.0

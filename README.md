# Recovery Scenario Planner

![CI](https://github.com/alexc-hue/recovery-scenario-planner/actions/workflows/tests.yml/badge.svg) [![codecov](https://codecov.io/gh/alexc-hue/recovery-scenario-planner/graph/badge.svg)](https://codecov.io/gh/alexc-hue/recovery-scenario-planner) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

The other five tools in this toolkit report a status. None of them answer
the next question a sponsor actually asks: "so what do we do about it."
This one does. Point it at a programme's current SPI/CPI, critical-path
delay, and top risk exposure, and it models three concrete recovery
options, add resources, re-sequence, accept the delay, against the same
CPM/EVM math the rest of the toolkit already uses, then ranks them with a
stated, one-sentence-per-option rationale instead of a gut call.

The project-controls toolkit is six tools:
[project-controls-dashboard](https://github.com/alexc-hue/project-controls-dashboard),
[schedule-health-analyzer](https://github.com/alexc-hue/schedule-health-analyzer),
[change-control-register](https://github.com/alexc-hue/change-control-register),
[risk-trend-tracker](https://github.com/alexc-hue/risk-trend-tracker),
[project-controls-reporting-engine](https://github.com/alexc-hue/project-controls-reporting-engine),
**recovery-scenario-planner** (this repo).
A separate practice model applies the same methods to data center
delivery, on synthetic data:
[commissioning-readiness-gate](https://github.com/alexc-hue/commissioning-readiness-gate).

![Before/after comparison](assets/before_after_comparison.png)

## Problem

A status report, even an integrated one, stops at "here's what's wrong."
It doesn't tell a sponsor what their actual choices are, what each one
costs, how much schedule it buys back, or what it does to risk exposure.
That gap gets filled by a gut call in a status meeting, usually the loudest
or most familiar option, rather than a comparison anyone actually ran the
numbers on.

## Approach

- Run the vendored CPM and EVM engines (unchanged, see Implementation)
  against the Thornmere programme's current status to get a starting
  point: SPI/CPI, the current critical-path delay, and portfolio risk
  exposure.
- Apply three canned, named, parametric interventions to that starting
  point, each a short, stated rule, not a simulation or a forecast. Work that
  hasn't started can't start before the status date in any of them:
  - **Add resources (crash the critical path).** Cut a stated 30% off the
    remaining duration of the still-open critical activities, at a stated
    $5,000 per day saved, and rerun the network. It keeps the schedule logic
    and pays for speed.
  - **Re-sequence / fast-track.** Convert one stated sequential pair
    (pre-commissioning checks into functional testing) from finish-to-start
    to running in parallel from the same upstream gate, and rerun the
    network. No predecessor is deleted from the activities that actually
    gate that pair, and performance testing, which follows it, waits for both.
    Running the work in parallel is how the real recovery behind this tool was
    done, "sequential phases are a scheduling assumption, not a physical law."
    Here it costs a stated $3,000 in coordination overhead against a stated
    exposure uplift on the two risks that already flag a compressed
    commissioning window.
  - **Accept the delay and re-baseline.** No schedule change. Recompute the
    revised EAC and risk exposure against the current forecast finish as
    the honest do-nothing comparison point.
- Rank the three with a stated decision-rule table (`src/recommend.py`):
  a 0-100 fit score built from three named, capped components, Recovery,
  Cost, Risk, plus one additional stated rule that penalizes accepting the
  delay outright when SPI is already below 0.90, a floor set in this repo. Every
  component is explainable in one sentence, no opaque scoring, no ML.
- Give a late day a cost, and count each option's remaining late days in its
  total. That one number decides the answer, so the report also shows which
  option comes first across a range of values.

## Implementation

Built in Python, and deliberately reuses rather than reimplements: the CPM
engine (`engines/schedule/cpm.py`), the schedule health comparison
(`engines/schedule/metrics.py`), the EVM functions
(`engines/dashboard/metrics.py`), and the risk trend scoring
(`engines/risk/metrics.py`) are the exact modules already published in
schedule-health-analyzer, project-controls-dashboard, and risk-trend-tracker,
vendored unchanged, same pattern project-controls-reporting-engine already
uses. No new CPM, EVM, or risk-scoring logic exists anywhere in this repo.
The only new code is `src/interventions.py` (the three canned scenarios),
`src/recommend.py` (the decision-rule table), `planner.py`
(orchestration), and a small chart-style/formatting layer also used elsewhere
in the toolkit. The sample data is the same fictional Thornmere LNG
Compressor Station Retrofit programme project-controls-reporting-engine
already uses, reused unchanged so both repos describe the same story from
different angles.

Each copy is listed in `engines/VENDORED.json` with the source commit it came
from. The tests check that no copy has been edited here, and a separate CI job
(on every push and weekly) checks that no source has moved on since.

Test coverage (the Codecov badge) is measured on this repo's own code,
`src/` and `planner.py`. The vendored engines are covered by the tests in
their source repos. Here, the tests check that each copy is unedited and
the sync job checks that it is current.

## Result

```
====================================================================
RECOVERY SCENARIO COMPARISON
Thornmere LNG Compressor Station Retrofit, as of 2026-08-01
====================================================================

Baseline finish:  2026-08-03
Cost performance to date: SPI 0.85  CPI 0.91  EAC (original scope) $2,637,363  VAC -$237,363

Option                                    Finish       Days recov.  Cost impact   Revised EAC   With late days  Risk exposure
----------------------------------------------------------------------------------------------------------------------------
Accept the delay and re-baseline          2026-09-02      +0                $0    $2,637,363         $72,000         30.0
Add resources (crash the critical path)   2026-08-23     +10           $50,000    $2,687,363         $98,000         30.0
Re-sequence / fast-track                  2026-08-26      +7            $3,000    $2,640,363         $58,200         35.5
With late days = cost impact plus $2,400 for each day after the baseline finish.

====================================================================
RECOVERY OPTION RANKING
Current status: SPI 0.85  CPI 0.91  critical-path delay +30d  open risk exposure 30
A late day is taken to cost $2,400
====================================================================

1. Re-sequence / fast-track  -  Fit score 51.0/100
   Recovery 9.3/40   Cost 30.0/30   Risk 11.7/30
   Recovers 7 days by running CM1->CM2 in parallel instead of back-to-back from 2026-08-01, for a stated $3,000 coordination cost, but raises exposure on the risks that already flag a compressed commissioning window (R03/R06) by a stated 25%.

2. Add resources (crash the critical path)  -  Fit score 43.3/100
   Recovery 13.3/40   Cost 0.0/30   Risk 30.0/30
   Buys back 10 days by paying for extra crew/shift capacity on the still-open critical activities, a stated 30% cut to their remaining duration at $5,000/day saved, $50,000 total.

3. Accept the delay and re-baseline  -  Fit score 15.0/100
   Recovery 0.0/40   Cost 0.0/30   Risk 30.0/30   (SPI penalty applied)
   No schedule change: forecast finish stays 2026-09-02, 30 days late against baseline, with nothing spent on recovery and no added risk. This is the option the other two get measured against, not a lever.

RECOMMENDATION at $2,400 a late day: Re-sequence / fast-track (fit score 51.0/100).

WHICH OPTION COMES FIRST, BY WHAT A LATE DAY COSTS
   $0 to $100            Accept the delay and re-baseline
   $150 to $13,150       Re-sequence / fast-track
   $13,200 and up        Add resources (crash the critical path) (checked to $24,000)
```

This block is checked in CI against what the script actually prints (see `tests/test_readme_result.py`), so it can't quietly fall out of date.

Fast-tracking recovers 7 of the 30 days for $3,000. Crashing recovers 10 for
$50,000. Functional testing could have started alongside the checks on 24 July,
but the status date is 1 August, so those eight days are already gone. Decided
on 24 July, the same move would have recovered 15.

The answer holds for a late day costing anywhere from about $150 to $13,150.
Below that, the days saved aren't worth the added risk. Above it, crashing's
three extra days pay for themselves in the score.

## Screenshots

**Before/after comparison** - forecast finish slip, and the cost of each option
with its remaining late days, side by side for all three.

![Before/after comparison](assets/before_after_comparison.png)

## Limitations

- Fast-tracking is modeled as one stated pair converting from
  finish-to-start to a full parallel start. A real fast-track decision is
  usually a partial overlap (start-to-start plus a lag), not always a full
  parallel run; this tool doesn't model partial lags, only whole-pair
  re-sequencing, deliberately, to keep the CPM engine itself completely
  unmodified.
- The risk exposure uplift from fast-tracking and the coordination/crash
  costs are stated, fixed parameters (25% uplift, $5,000/day, $3,000 flat),
  not derived from the risk register or a cost model. A real recovery
  decision would need those numbers from the PMO and commercial function,
  not a flat assumption.
- A late day costs $2,400 in the sample, 0.1% of the original budget. That is
  an assumption, not a market rate. Set `LATE_DAY_COST` to your contract's
  delay damages plus the site overheads you keep paying, and check it against
  the range the report prints. It is a flat rate, with no cap.
- Crashing is modeled with zero added risk exposure, although extra crews and
  shifts on a site carry coordination and safety risk of their own.
- Only work that hasn't started is held to the status date. An activity in
  progress keeps the finish its duration gives, so update that duration if it
  is running late.
- The fit score's three components and the SPI penalty rule are one
  reasonable, explainable weighting, not the only defensible one. Change
  the ceilings or the risk tolerance band and a different option can win;
  the point is that every input to that outcome is visible and stated, not
  that this is the single correct answer.
- No Monte Carlo or probabilistic simulation, no resource leveling, no
  multi-scenario what-if UI, and no ML-based recommendation, on purpose.
  This models named, parametric choices a PM would actually consider, not
  a forecast of unknown ones.
- Descope was considered as a fourth intervention and left out: none of
  the programme's remaining commissioning activities in this dataset is a
  genuine low-value candidate to cut, and fabricating one just to fill a
  fourth slot would have been less honest than leaving it out.
- Size-tested with `benchmarks/size_test.py` on a 2018 laptop (Intel
  i7-8750H, Python 3.14), single runs, so treat the numbers as a guide: all
  three scenarios and four CPM passes run in about 1 second for 1,000
  activities, 4 seconds for 10,000 and 19 seconds for 50,000.

## What I learned

The interesting design problem wasn't the math, all of it already existed
in three of the other repos, it was making the fast-track intervention honest
without touching the vendored CPM engine at all. The clean way to do that
turned out to be re-timing the predecessor graph itself (one pair's
finish-to-start link becomes a shared-start link) and letting the same
unmodified forward/backward pass recompute the consequences, rather than
writing a second, parallel scheduling algorithm just for this repo.

Up to version 1.2 that was not enough. The engine schedules on logic alone, so
the re-timed activity landed eight days before the status date and the tool
claimed 15 days recovered instead of 7. The status date is now part of the
network too, as one finished activity that all unstarted work waits for. And
moving a link has a second end: whatever followed the pair has to wait for both
halves, or the slower one can still be running when the programme "finishes".

## Run it

```bash
pip install -r requirements.txt
python planner.py
```

Swap in your own `data/activities.csv`, `data/cost_schedule_timeseries.csv`,
and `data/risk_snapshots.csv` (same schemas as schedule-health-analyzer,
project-controls-dashboard, and risk-trend-tracker) and adjust the
parameters at the top of `src/interventions.py` (which activities to
fast-track, crash percentage, cost-per-day, risk uplift) to point this at a
real recovery decision. The `BAC`/`PROJECT_START`/`STATUS_DATE`/`LATE_DAY_COST`
constants near the top of `planner.py` are this fictional programme's assumptions
too, not read from the CSVs, so update those by hand as well.

To see how it copes with bigger generated schedules, run `python
benchmarks/size_test.py`. It prints run time and peak memory at each size.
It's a hand-run check, not part of the test suite; measured numbers are
under Limitations.

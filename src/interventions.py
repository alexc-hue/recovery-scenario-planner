"""Canned, parametric recovery interventions for the Thornmere programme.

Three named adjustments to the vendored CPM engine's inputs, each
re-run through the exact same unmodified engine (see engines/schedule/cpm.py).
None of this is a simulation or a machine-learned forecast: every
intervention is a short rule a project controls function could say out loud
in a status meeting, then a rerun of the same forward/backward-pass CPM the
rest of the toolkit already uses.

  1. add_resources  - crash the critical path (expensive, blunt)
  2. fast_track      - re-sequence a chosen sequential pair to run in
                        parallel (the lever actually used in the real
                        recovery this repo is modeled on)
  3. do_nothing       - accept the delay and re-baseline; the
                        do-nothing comparison point

All three are scheduled from the status date: work that hasn't started can't
start before it, whatever the network logic alone would allow.

See recommend.py for how these three get ranked against a given programme
status, and planner.py for how they're run end to end.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from engines.risk import metrics as risk_metrics
from engines.schedule import cpm as cpm_engine
from engines.schedule import metrics as sched

# The percentages and dollar figures below are the author's assumptions for the
# sample programme; replace them with your own estimates.

# ---- Add resources (crash the critical path) ---------------------------
# The option that keeps the schedule logic and pays for speed instead, to weigh
# against re-sequencing.
CRASH_PCT = 0.30            # cut this share off the REMAINING duration of not-yet-complete critical activities
CRASH_COST_PER_DAY = 5000   # $ per day of schedule recovered; flat, no learning curve modeled

# ---- Re-sequence / fast-track -------------------------------------------
# "Sequential phases are a scheduling assumption, not a physical law": CM1
# (Pre-commissioning Checks) and CM2 (Functional Testing) are linked
# finish-to-start in the source data, but functional-test planning and setup
# doesn't actually require every pre-commissioning check signed off first,
# only the checks for the specific loop under test. No predecessor is
# deleted from the activities that gate this pair (M2, E3 still gate CM1
# exactly as before). The CM1->CM2 link moves: CM2 starts from the same
# upstream gate as CM1 instead of waiting on CM1's finish, and whatever
# followed CM2 now waits for CM1 as well, so the checks still have to be
# complete before performance testing.
FAST_TRACK_PAIRS = [("CM1", "CM2")]      # (upstream, downstream): downstream now starts when upstream starts
FAST_TRACK_COORDINATION_COST = 3000      # $ flat: added QA/inspection overhead for running the pair concurrently
FAST_TRACK_RISK_UPLIFT_PCT = 0.25        # exposure uplift applied to the compression-sensitive risks below
FAST_TRACK_SENSITIVE_RISK_IDS = ["R03", "R06"]  # risks explicitly about a compressed commissioning window


@dataclass
class ScenarioResult:
    name: str
    label: str
    activities: pd.DataFrame
    comparison: pd.DataFrame
    forecast_finish: pd.Timestamp
    slip_days: int          # forecast finish vs. the original baseline
    days_recovered: int     # forecast finish pulled back vs. the do-nothing forecast
    cost_impact: float      # incremental $ to apply this intervention (0 if none)
    risk_exposure: float    # portfolio exposure after this intervention's effect, if any
    rationale: str          # one sentence, printed alongside the fit score


_DATA_DATE = "__STATUS_DATE__"  # id of the helper row below; never reaches an output


def _current_cpm(activities: pd.DataFrame, project_start: str, status_date: str) -> cpm_engine.CpmResult:
    """Current-duration CPM with no unstarted activity before the status date.

    The vendored engine has no data date: it schedules on logic alone, so an
    activity freed from its predecessor could be placed before today. This adds
    one completed activity running from the project start to the status date,
    makes everything not yet started wait for it, and takes it out of the
    result again. Activities already in progress keep their calculated dates.
    """
    start = pd.Timestamp(project_start)
    not_started = ~(activities["percent_complete"] > 0)
    elapsed = (pd.Timestamp(status_date) - start).days
    if elapsed <= 0 or not not_started.any():
        return cpm_engine.run_cpm(activities, duration_col="current_duration_days", start_date=start)

    network = activities[["activity_id", "predecessors", "current_duration_days"]].copy()
    network["predecessors"] = [
        [*preds, _DATA_DATE] if waits else preds for preds, waits in zip(network["predecessors"], not_started)
    ]
    network = pd.concat([network, pd.DataFrame([{
        "activity_id": _DATA_DATE, "predecessors": [], "current_duration_days": elapsed,
    }])], ignore_index=True)
    result = cpm_engine.run_cpm(network, duration_col="current_duration_days", start_date=start)
    schedule = result.schedule[result.schedule["activity_id"] != _DATA_DATE].reset_index(drop=True)
    return cpm_engine.CpmResult(schedule=schedule, project_finish=result.project_finish)


def do_nothing(
    activities: pd.DataFrame,
    baseline_result: cpm_engine.CpmResult,
    project_start: str,
    status_date: str,
    portfolio_exposure: float,
) -> ScenarioResult:
    """Accept the delay and re-baseline: no schedule change, the comparison point."""
    current = _current_cpm(activities, project_start, status_date)
    comparison = sched.compare_schedules(activities, baseline_result, current)
    slip = (current.project_finish - baseline_result.project_finish).days

    return ScenarioResult(
        name="do_nothing",
        label="Accept the delay and re-baseline",
        activities=activities,
        comparison=comparison,
        forecast_finish=current.project_finish,
        slip_days=slip,
        days_recovered=0,
        cost_impact=0.0,
        risk_exposure=portfolio_exposure,
        rationale=(
            f"No schedule change: forecast finish stays {current.project_finish.date()}, "
            f"{slip} days late against baseline, with nothing spent on recovery and no added risk. "
            f"This is the option the other two get measured against, not a lever."
        ),
    )


def add_resources(
    activities: pd.DataFrame,
    baseline_result: cpm_engine.CpmResult,
    project_start: str,
    status_date: str,
    current_before_finish: pd.Timestamp,
    portfolio_exposure: float,
    current_before_comparison: pd.DataFrame,
) -> ScenarioResult:
    """Crash the critical path: pay to shrink remaining duration on not-yet-complete critical activities."""
    critical_ids = set(current_before_comparison.loc[current_before_comparison["is_critical"], "activity_id"])

    crashed = activities.copy()
    total_days_cut = 0
    for i, row in crashed.iterrows():
        if row["activity_id"] in critical_ids and row["percent_complete"] < 100:
            remaining = row["current_duration_days"] * (1 - row["percent_complete"] / 100)
            if remaining <= 0:
                # Nothing left to crash (e.g. a 0-day milestone). The 1-day
                # floor below would otherwise make it longer, not shorter.
                continue
            cut = remaining * CRASH_PCT
            # Crashing never lengthens an activity: the 1-day floor applies
            # only to activities already longer than a day.
            new_duration = min(row["current_duration_days"], max(1, round(row["current_duration_days"] - cut)))
            # Clamp to zero: a guard on the reported benefit, so a duration
            # that didn't shrink can never count as a negative cut in the
            # aggregated total_days_cut.
            applied_cut = max(0, row["current_duration_days"] - new_duration)
            crashed.at[i, "current_duration_days"] = new_duration
            total_days_cut += applied_cut

    current = _current_cpm(crashed, project_start, status_date)
    comparison = sched.compare_schedules(crashed, baseline_result, current)
    slip = (current.project_finish - baseline_result.project_finish).days
    days_recovered = (current_before_finish - current.project_finish).days
    cost = total_days_cut * CRASH_COST_PER_DAY

    return ScenarioResult(
        name="add_resources",
        label="Add resources (crash the critical path)",
        activities=crashed,
        comparison=comparison,
        forecast_finish=current.project_finish,
        slip_days=slip,
        days_recovered=days_recovered,
        cost_impact=cost,
        risk_exposure=portfolio_exposure,  # unaffected: extra crew doesn't touch the compression risks below
        rationale=(
            f"Buys back {days_recovered} days by paying for extra crew/shift capacity on the "
            f"still-open critical activities, a stated {CRASH_PCT:.0%} cut to their remaining "
            f"duration at ${CRASH_COST_PER_DAY:,}/day saved, ${cost:,.0f} total."
        ),
    )


def fast_track(
    activities: pd.DataFrame,
    baseline_result: cpm_engine.CpmResult,
    project_start: str,
    status_date: str,
    current_before_finish: pd.Timestamp,
    risk_snapshots: pd.DataFrame,
    portfolio_exposure: float,
) -> ScenarioResult:
    """Re-sequence a chosen sequential pair to run in parallel. No predecessor is deleted from
    the activities gating the pair, and whatever follows the pair waits for both of them."""
    resequenced = activities.copy()
    original_pred_map = dict(zip(resequenced["activity_id"], resequenced["predecessors"]))
    pred_map = dict(original_pred_map)
    for upstream, downstream in FAST_TRACK_PAIRS:
        # Read from the original, unmutated map so a chained pair (upstream of
        # one = downstream of another) can't pick up an already-overwritten
        # predecessor list from an earlier iteration of this loop.
        # Swap only the upstream->downstream link: the downstream now waits on
        # the upstream's own predecessors, plus any other predecessors it
        # already had (dropping those would overstate the recovery).
        upstream_preds = list(original_pred_map[upstream])
        others = [p for p in original_pred_map[downstream] if p != upstream and p not in upstream_preds]
        pred_map[downstream] = upstream_preds + others
    # With the pair in parallel, the downstream's finish no longer implies the
    # upstream is done, so the downstream's followers have to wait for both.
    for upstream, downstream in FAST_TRACK_PAIRS:
        for aid, preds in original_pred_map.items():
            if downstream in preds and upstream not in pred_map[aid]:
                pred_map[aid] = [*pred_map[aid], upstream]
    resequenced["predecessors"] = resequenced["activity_id"].map(pred_map)

    current = _current_cpm(resequenced, project_start, status_date)
    comparison = sched.compare_schedules(resequenced, baseline_result, current)
    slip = (current.project_finish - baseline_result.project_finish).days
    days_recovered = (current_before_finish - current.project_finish).days

    latest_date = risk_snapshots["snapshot_date"].max()
    # Same open-risk rule as the exposure total: a closed risk can't be made worse.
    latest = risk_snapshots[(risk_snapshots["snapshot_date"] == latest_date) & risk_metrics._is_open(risk_snapshots)]
    sensitive_exposure = latest.loc[latest["risk_id"].isin(FAST_TRACK_SENSITIVE_RISK_IDS), "exposure"].sum()
    uplifted_exposure = portfolio_exposure + sensitive_exposure * FAST_TRACK_RISK_UPLIFT_PCT

    pairs_desc = ", ".join(f"{u}->{d}" for u, d in FAST_TRACK_PAIRS)
    risk_desc = "/".join(FAST_TRACK_SENSITIVE_RISK_IDS)
    return ScenarioResult(
        name="fast_track",
        label="Re-sequence / fast-track",
        activities=resequenced,
        comparison=comparison,
        forecast_finish=current.project_finish,
        slip_days=slip,
        days_recovered=days_recovered,
        cost_impact=FAST_TRACK_COORDINATION_COST,
        risk_exposure=uplifted_exposure,
        rationale=(
            f"Recovers {days_recovered} days by running {pairs_desc} in parallel instead of "
            f"back-to-back from {status_date}, for a stated ${FAST_TRACK_COORDINATION_COST:,} "
            f"coordination cost, but raises exposure on the risks that already flag "
            f"a compressed commissioning window ({risk_desc}) by a stated "
            f"{FAST_TRACK_RISK_UPLIFT_PCT:.0%}."
        ),
    )

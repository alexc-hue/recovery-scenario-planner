"""Tests for the 1.3.0 fixes: work can't start before the status date, whatever
follows a fast-tracked pair waits for both halves of it, and a late day has a
cost. The first two use the sample programme, where the bugs showed.
"""

from __future__ import annotations

import pandas as pd
import pytest

import planner
from src import recommend
from src.interventions import ScenarioResult, do_nothing, fast_track

STATUS = pd.Timestamp(planner.STATUS_DATE)


def _scenarios(**durations):
    """The sample's three scenarios by name, with some current durations replaced."""
    activities, summary, snapshots, exposure = planner.load_programme_status()
    for activity_id, days in durations.items():
        activities.loc[activities["activity_id"] == activity_id, "current_duration_days"] = days
    baseline, scenarios = planner.build_scenarios(activities, snapshots, exposure)
    return baseline, {s.name: s for s in scenarios}, summary, exposure


# --- status date --------------------------------------------------------------

def test_no_option_starts_new_work_before_the_status_date():
    """Fast-tracking placed Functional Testing on 2026-07-24, eight days before
    the 1 August status date, and claimed 15 days recovered. It is 7."""
    _, scenarios, _, _ = _scenarios()
    for scenario in scenarios.values():
        plan = scenario.comparison
        assert (plan.loc[plan["percent_complete"] == 0, "current_start"] >= STATUS).all(), scenario.name

    fast = scenarios["fast_track"]
    assert fast.comparison.set_index("activity_id").loc["CM2", "current_start"] == STATUS
    assert fast.forecast_finish == pd.Timestamp("2026-08-26")
    assert fast.days_recovered == 7


def test_status_date_leaves_the_baseline_and_the_other_options_alone():
    baseline, scenarios, _, _ = _scenarios()
    assert baseline.project_finish == pd.Timestamp("2026-08-03")
    assert scenarios["do_nothing"].forecast_finish == pd.Timestamp("2026-09-02")
    assert scenarios["add_resources"].forecast_finish == pd.Timestamp("2026-08-23")
    assert scenarios["add_resources"].cost_impact == pytest.approx(50000)


def test_the_status_date_helper_row_never_reaches_an_output():
    activities, _, _, _ = planner.load_programme_status()
    _, scenarios, _, _ = _scenarios()
    for scenario in scenarios.values():
        assert list(scenario.activities["activity_id"]) == list(activities["activity_id"])
        assert set(scenario.comparison["activity_id"]) == set(activities["activity_id"])
        named = {p for preds in scenario.activities["predecessors"] for p in preds}
        assert named <= set(activities["activity_id"])


def test_an_unstarted_activity_with_no_predecessor_starts_at_the_status_date():
    activities = pd.DataFrame({
        "activity_id": ["A", "B"], "predecessors": [[], []], "activity_name": ["Done", "To do"],
        "phase": ["T", "T"], "status": ["Complete", "Not Started"], "percent_complete": [100, 0],
        "current_duration_days": [5, 4], "baseline_duration_days": [5, 4],
    })
    baseline = planner.cpm_engine.run_cpm(activities, "baseline_duration_days", pd.Timestamp("2026-01-01"))
    result = do_nothing(activities=activities, baseline_result=baseline, project_start="2026-01-01",
                        status_date="2026-02-01", portfolio_exposure=0.0)
    assert result.forecast_finish == pd.Timestamp("2026-02-05")


# --- what follows a fast-tracked pair ------------------------------------------

@pytest.mark.parametrize("checks_days", [15, 35])
def test_the_pairs_follower_waits_for_both_halves(checks_days):
    """CM1 was left with no successor. Both halves take 15 days in the sample,
    which hid it: with 35-day checks, performance testing started before the
    checks were done and the option claimed 25 days instead of 15."""
    _, scenarios, _, _ = _scenarios(CM1=checks_days)
    plan = scenarios["fast_track"].comparison.set_index("activity_id")
    assert plan.loc["CM3", "current_start"] == plan.loc[["CM1", "CM2"], "current_finish"].max()
    if checks_days == 35:
        assert scenarios["fast_track"].days_recovered == 15


def test_a_closed_risk_gets_no_fast_track_uplift():
    activities, _, snapshots, exposure = planner.load_programme_status()
    baseline, scenarios, _, _ = _scenarios()
    snapshots.loc[snapshots["risk_id"] == "R06", "status"] = "Closed"
    result = fast_track(
        activities=activities, baseline_result=baseline, project_start=planner.PROJECT_START,
        status_date=planner.STATUS_DATE, current_before_finish=scenarios["do_nothing"].forecast_finish,
        risk_snapshots=snapshots, portfolio_exposure=20.0,
    )
    assert result.risk_exposure == pytest.approx(20.0 + 12 * 0.25)  # R03 only


# --- cost of a late day ---------------------------------------------------------

def _ranked(late_day_cost):
    _, scenarios, summary, exposure = _scenarios()
    slip = scenarios["do_nothing"].slip_days
    ranked = recommend.rank_scenarios(
        list(scenarios.values()), slip, summary["spi"], summary["cpi"], exposure, late_day_cost)
    return {r["name"]: r for r in ranked}, ranked[0]["name"]


def test_total_cost_adds_the_days_still_late():
    scenario = ScenarioResult(
        name="x", label="x", activities=None, comparison=None, forecast_finish=None,
        slip_days=20, days_recovered=10, cost_impact=5000, risk_exposure=0, rationale="",
    )
    assert recommend.total_cost(scenario, 1000) == 25000
    scenario.slip_days = -3  # finishing early is not a credit
    assert recommend.total_cost(scenario, 1000) == 5000


def test_first_option_depends_on_what_a_late_day_costs():
    """With a late day at $0, as up to 1.2.6, the tool would advise accepting a
    30-day delay at SPI 0.85."""
    assert _ranked(0)[1] == "do_nothing"
    assert _ranked(planner.LATE_DAY_COST)[1] == "fast_track"
    assert _ranked(20000)[1] == "add_resources"


def test_accepting_the_delay_pays_for_its_late_days():
    """30 late days at $2,400 cost $72,000, more than fast-tracking's $58,200 in
    total, so accepting the delay can't keep full marks on cost."""
    scores, _ = _ranked(2400)
    assert scores["do_nothing"]["cost_component"] == 0.0
    assert scores["fast_track"]["cost_component"] == 30.0


def test_printed_bands_cover_the_range_and_match_the_ranking():
    _, scenarios, summary, exposure = _scenarios()
    bands = recommend.ranking_by_late_day_cost(
        list(scenarios.values()), 30, summary["spi"], summary["cpi"], exposure, up_to=24000)
    assert [(low, high) for low, high, _ in bands] == [(0, 100), (150, 13150), (13200, 24000)]
    by_label = {s.label: s.name for s in scenarios.values()}
    for low, high, label in bands:
        assert _ranked(low)[1] == _ranked(high)[1] == by_label[label]

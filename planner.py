"""
Recovery Scenario Planner
------------------------------------
Runs the vendored CPM and EVM engines (see engines/) against the Thornmere
programme's current status, applies each of the three canned interventions
in src/interventions.py, and prints a before/after comparison plus the
ranked recommendation with rationale from src/recommend.py.

This adds no new EVM, CPM, or risk-scoring logic: all of that already exists
in the standalone toolkit repos this account publishes, vendored unchanged
under engines/ (see each module's header for its source). The only new code
is the intervention parametrization, the decision-rule scoring, and this
orchestration layer, following the same pattern
project-controls-reporting-engine already uses to compose the toolkit's
engines against one shared programme.

Run:
    pip install -r requirements.txt
    python planner.py
"""

from __future__ import annotations

import os

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

from engines import chart_style
from engines.dashboard import metrics as dash_metrics
from engines.formatting import money
from engines.risk import metrics as risk_metrics
from engines.schedule import cpm as cpm_engine
from engines.schedule import metrics as sched_metrics
from src import interventions, recommend

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")

# Edit these to match your own recovery decision: see README ("point this
# at your own data"). They aren't read from the CSVs: BAC/PROJECT_START/
# STATUS_DATE are this fictional programme's assumptions, and swapping in
# your own CSVs without also updating these will compute a real recovery
# decision against the wrong budget, dates, and status cutoff. See also
# src/interventions.py for the intervention-specific parameters (which
# activities to fast-track, crash percentage, cost-per-day, risk uplift).
BAC = 2_400_000
PROJECT_START = "2026-01-05"
STATUS_DATE = "2026-08-01"
# What one day of finishing late costs: delay damages, site overheads, or both.
# 0.1% of the original budget is an assumption for the sample. Use your
# contract's own rate. The report also shows which option comes first at other
# values, up to ten times this one.
LATE_DAY_COST = 0.001 * BAC

# Chart generation is best-effort, but only for genuinely environmental
# failure modes: an unwritable assets dir (OSError) or a matplotlib backend/
# rendering failure (RuntimeError). KeyError/TypeError/ValueError are
# deliberately NOT caught here: those are exactly the exceptions a real
# coding bug (a typo'd attribute, a wrong type passed in) would raise, and
# swallowing them into a one-line "chart generation skipped" message would
# hide the bug instead of surfacing it.
CHART_EXCEPTIONS = (OSError, RuntimeError)


def load_programme_status():
    activities = sched_metrics.load_activities(os.path.join(DATA_DIR, "activities.csv"))

    ts = dash_metrics.load_timeseries(os.path.join(DATA_DIR, "cost_schedule_timeseries.csv"))
    summary = dash_metrics.project_summary(ts, BAC)

    snapshots = risk_metrics.load_snapshots(os.path.join(DATA_DIR, "risk_snapshots.csv"))
    exposure_trend = risk_metrics.portfolio_exposure_trend(snapshots)
    portfolio_exposure = float(exposure_trend["total_exposure"].iloc[-1])

    return activities, summary, snapshots, portfolio_exposure


def build_scenarios(activities, snapshots, portfolio_exposure):
    baseline_result = cpm_engine.run_cpm(
        activities, duration_col="baseline_duration_days", start_date=pd.Timestamp(PROJECT_START)
    )

    do_nothing = interventions.do_nothing(
        activities=activities, baseline_result=baseline_result, project_start=PROJECT_START,
        status_date=STATUS_DATE, portfolio_exposure=portfolio_exposure,
    )
    # Keyword args on purpose: add_resources and fast_track both end with
    # portfolio_exposure and a schedule or risk dataframe, in opposite order.
    add_resources = interventions.add_resources(
        activities=activities, baseline_result=baseline_result, project_start=PROJECT_START,
        status_date=STATUS_DATE, current_before_finish=do_nothing.forecast_finish,
        portfolio_exposure=portfolio_exposure, current_before_comparison=do_nothing.comparison,
    )
    fast_track = interventions.fast_track(
        activities=activities, baseline_result=baseline_result, project_start=PROJECT_START,
        status_date=STATUS_DATE, current_before_finish=do_nothing.forecast_finish,
        risk_snapshots=snapshots, portfolio_exposure=portfolio_exposure,
    )

    return baseline_result, [do_nothing, add_resources, fast_track]


def print_comparison(baseline_result, scenarios, summary) -> None:
    print("=" * 68)
    print("RECOVERY SCENARIO COMPARISON")
    print("Thornmere LNG Compressor Station Retrofit, as of", STATUS_DATE)
    print("=" * 68)
    print()
    print(f"Baseline finish:  {baseline_result.project_finish.date()}")
    print(
        f"Cost performance to date: SPI {summary['spi']:.2f}  CPI {summary['cpi']:.2f}  "
        f"EAC (original scope) {money(summary['eac'])}  VAC {money(summary['vac'])}"
    )
    print()
    print(f"{'Option':42}{'Finish':13}{'Days recov.':13}{'Cost impact':14}{'Revised EAC':14}"
          f"{'With late days':16}{'Risk exposure':>13}")
    print("-" * 124)
    for s in scenarios:
        revised_eac = summary["eac"] + s.cost_impact
        print(
            f"{s.label:42}{s.forecast_finish.date().isoformat():13}"
            f"{s.days_recovered:>+5d}        "
            f"{money(s.cost_impact):>10}    "
            f"{money(revised_eac):>10}    "
            f"{money(recommend.total_cost(s, LATE_DAY_COST)):>12}    "
            f"{s.risk_exposure:>9.1f}"
        )
    print(f"With late days = cost impact plus {money(LATE_DAY_COST)} for each day after the baseline finish.")
    print()


def chart_comparison(scenarios) -> str | None:
    """Generate a simple before/after bar chart: forecast finish slip and cost per option."""
    try:
        labels = [s.label for s in scenarios]
        slips = [s.slip_days for s in scenarios]
        costs = [s.cost_impact for s in scenarios]
        # The palette assumes exactly 3 canned scenarios (do_nothing,
        # add_resources, fast_track) by design. Assert that invariant with a
        # clear message instead of cycling colors, which would silently
        # assign two different scenarios the same color and misrepresent
        # the chart, a bad failure mode for a tool whose whole point is
        # accurate reporting.
        assert len(scenarios) <= 3, (
            f"chart_comparison has only 3 palette colors but got {len(scenarios)} scenarios; "
            "extend the palette deliberately before adding a 4th scenario"
        )
        colors = [chart_style.SERIES_1, chart_style.SERIES_2, chart_style.SERIES_3][:len(scenarios)]

        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

        ax = axes[0]
        ax.barh(labels, slips, color=colors)
        ax.set_title("Forecast finish slip vs. baseline (days)")
        ax.axvline(0, color=chart_style.INK, linewidth=0.8, alpha=0.6)
        ax.grid(color=chart_style.GRID, linewidth=0.6, axis="x")

        ax = axes[1]
        late = [max(0, s.slip_days) * LATE_DAY_COST for s in scenarios]
        ax.barh(labels, costs, color=colors)
        ax.barh(labels, late, left=costs, color=colors, alpha=0.35)
        ax.set_title(f"Cost of the option (solid) and of its late days at {money(LATE_DAY_COST)} each (faded)",
                     fontsize=10)
        ax.set_yticklabels([])
        ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x / 1000:.0f}k"))
        ax.grid(color=chart_style.GRID, linewidth=0.6, axis="x")

        chart_style.apply_chrome(fig, axes)
        fig.suptitle("Recovery Scenario Comparison: Thornmere LNG Compressor Station Retrofit",
                     fontsize=12, color=chart_style.INK)
        fig.tight_layout()
        out_path = os.path.join(ASSETS_DIR, "before_after_comparison.png")
        fig.savefig(out_path, dpi=140, facecolor=chart_style.CHART_BG)
        plt.close(fig)
        return out_path
    except CHART_EXCEPTIONS as exc:
        print(f"(chart generation skipped: {exc!r})")
        return None


def main() -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)

    activities, summary, snapshots, portfolio_exposure = load_programme_status()
    baseline_result, scenarios = build_scenarios(activities, snapshots, portfolio_exposure)

    print_comparison(baseline_result, scenarios, summary)

    do_nothing = next(s for s in scenarios if s.name == "do_nothing")
    status = (do_nothing.slip_days, summary["spi"], summary["cpi"], portfolio_exposure)
    ranked = recommend.rank_scenarios(scenarios, *status, LATE_DAY_COST)
    recommend.print_recommendation(ranked, summary["spi"], summary["cpi"], do_nothing.slip_days,
                                   portfolio_exposure, LATE_DAY_COST)
    print()
    recommend.print_late_day_bands(
        recommend.ranking_by_late_day_cost(scenarios, *status, up_to=round(10 * LATE_DAY_COST))
    )

    chart_path = chart_comparison(scenarios)
    if chart_path:
        print()
        print("-" * 68)
        print(f"Comparison chart saved to {chart_path}")


if __name__ == "__main__":
    main()

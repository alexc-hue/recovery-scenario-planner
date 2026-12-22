"""Schedule health metrics: baseline vs current CPM comparison and a composite health score.

Vendored from github.com/alexc-hue/schedule-health-analyzer (src/metrics.py),
unchanged except the import path for the local cpm module.
"""

from __future__ import annotations

import pandas as pd

from engines.schedule import cpm

# Both thresholds are the author's assumptions, not a published standard.
NEAR_CRITICAL_DAYS = 5    # current float at or below this counts as near-critical
EROSION_THRESHOLD_DAYS = 10  # float lost at or beyond this counts as "eroded"


def load_activities(path: str) -> pd.DataFrame:
    # IDs are text, even when they look like numbers: read as numbers, a list of
    # single predecessors comes back as "10.0" and matches no activity.
    df = pd.read_csv(path, dtype={"activity_id": str, "predecessors": str})
    df["activity_id"] = df["activity_id"].str.strip()
    df["predecessors"] = df["predecessors"].fillna("").apply(
        lambda s: [p.strip() for p in str(s).split(";") if p.strip()]
    )
    return df


def run_baseline_and_current(activities: pd.DataFrame, project_start: str):
    start = pd.Timestamp(project_start)
    baseline = cpm.run_cpm(activities, duration_col="baseline_duration_days", start_date=start)
    current = cpm.run_cpm(activities, duration_col="current_duration_days", start_date=start)
    return baseline, current


def compare_schedules(activities: pd.DataFrame, baseline: cpm.CpmResult, current: cpm.CpmResult) -> pd.DataFrame:
    # cpm.py internally collapses duplicate activity_id rows (dict keying keeps the
    # last occurrence) before running CPM, so mirror that here: dedupe by activity_id,
    # keeping the last occurrence, before merging/comparing. Otherwise a duplicate id
    # in the input would double-count that activity against the deduped CPM output.
    deduped_activities = activities.drop_duplicates(subset="activity_id", keep="last")
    merged = (
        deduped_activities[["activity_id", "activity_name", "phase", "status", "percent_complete"]]
        .merge(
            baseline.schedule[["activity_id", "early_start", "early_finish", "total_float"]].rename(
                columns={"early_start": "baseline_start", "early_finish": "baseline_finish",
                         "total_float": "baseline_float"}
            ),
            on="activity_id",
        )
        .merge(
            current.schedule[["activity_id", "early_start", "early_finish", "total_float", "is_critical"]].rename(
                columns={"early_start": "current_start", "early_finish": "current_finish",
                         "total_float": "current_float"}
            ),
            on="activity_id",
        )
    )
    merged["slip_days"] = (merged["current_finish"] - merged["baseline_finish"]).dt.days
    merged["float_erosion"] = merged["baseline_float"] - merged["current_float"]
    merged["is_near_critical"] = (~merged["is_critical"]) & (merged["current_float"] <= NEAR_CRITICAL_DAYS)
    return merged


def schedule_health_score(comparison: pd.DataFrame, baseline_finish: pd.Timestamp, current_finish: pd.Timestamp) -> dict:
    """Score schedule health from 0 to 100 as the sum of three components.

    Slip (0 to 50): 50, less 1.5 points per calendar day the current finish is
    later than baseline. Float erosion (0 to 25): 25 times the share of
    activities that have not lost EROSION_THRESHOLD_DAYS or more of float.
    Critical concentration (0 to 25): 25 times the share of activities that are
    neither critical nor near-critical.

    The 50/25/25 weighting and the 1.5 points per day are the author's
    assumptions, not a published standard.
    """
    slip_days = (current_finish - baseline_finish).days
    schedule_score = min(50.0, max(0.0, 50.0 - slip_days * 1.5))

    eroded_share = (comparison["float_erosion"] >= EROSION_THRESHOLD_DAYS).mean()
    erosion_score = 25.0 * (1 - eroded_share)

    critical_share = (comparison["is_critical"] | comparison["is_near_critical"]).mean()
    concentration_score = 25.0 * (1 - critical_share)

    total = schedule_score + erosion_score + concentration_score
    return {
        "slip_days": slip_days,
        "schedule_score": round(schedule_score, 1),
        "erosion_score": round(erosion_score, 1),
        "concentration_score": round(concentration_score, 1),
        "total_score": round(max(0.0, min(100.0, total)), 1),
        "pct_activities_eroded": round(eroded_share * 100, 1),
        "pct_activities_critical_or_near": round(critical_share * 100, 1),
    }

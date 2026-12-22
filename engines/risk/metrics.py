"""Risk trend metrics: exposure over time, per-risk trajectory, mitigation effectiveness.

Vendored unchanged from github.com/alexc-hue/risk-trend-tracker
(src/metrics.py).
"""

from __future__ import annotations

from typing import NamedTuple

import pandas as pd

TREND_THRESHOLD = 2  # exposure delta at or beyond this counts as worsening/improving, not stable
MIN_SHARED_RISKS = 3  # fewer open risks than this in both the first and last snapshots is too few to score a trend
CLOSED_STATUSES = {"closed", "resolved"}
ASSESSED_VERDICTS = ("Effective", "Ineffective", "Held Steady")


def load_snapshots(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["snapshot_date", "mitigation_due_date"])
    df["exposure"] = df["probability"] * df["impact"]
    return df.sort_values(["risk_id", "snapshot_date"]).reset_index(drop=True)


def _is_open(snapshots: pd.DataFrame) -> pd.Series:
    """True for each row whose status isn't Closed or Resolved.

    A register that keeps its closed risks repeats their last score on every
    later row. That score is history, not exposure, so a closed row is treated
    the same as a risk taken off the register. With no status column every row
    counts as open.
    """
    if "status" not in snapshots.columns:
        return pd.Series(True, index=snapshots.index)
    return ~snapshots["status"].map(lambda s: str(s).strip().lower() in CLOSED_STATUSES).astype(bool)


def portfolio_exposure_trend(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Total exposure across the risks open at each snapshot date."""
    return (
        snapshots["exposure"].where(_is_open(snapshots), 0)
        .groupby(snapshots["snapshot_date"])
        .sum()
        .reset_index()
        .rename(columns={"exposure": "total_exposure"})
        .sort_values("snapshot_date")
    )


def _delta_trend(delta: float) -> str:
    if delta >= TREND_THRESHOLD:
        return "Worsening"
    if delta <= -TREND_THRESHOLD:
        return "Improving"
    return "Stable"


def per_risk_trajectory(snapshots: pd.DataFrame, latest_snapshot: pd.Timestamp) -> pd.DataFrame:
    """First vs. last recorded exposure per risk, classified as a trend."""
    has_status = "status" in snapshots.columns and snapshots["status"].notna().any()
    # One sort and two drop_duplicates give each risk's first and last row, in
    # the same order as grouping by risk_id.
    ordered = snapshots[snapshots["risk_id"].notna()].sort_values(["risk_id", "snapshot_date"], kind="stable")
    firsts = ordered.drop_duplicates("risk_id", keep="first")
    lasts = ordered.drop_duplicates("risk_id", keep="last")
    last_statuses = lasts["status"] if has_status else pd.Series([None] * len(lasts))
    rows = []
    for first_date, first_exp, last_date, last_exp, risk_id, description, category, status in zip(
        firsts["snapshot_date"], firsts["exposure"], lasts["snapshot_date"], lasts["exposure"],
        lasts["risk_id"], lasts["description"], lasts["category"], last_statuses,
    ):
        delta = last_exp - first_exp
        missing_from_latest = last_date < latest_snapshot
        last_status = str(status).strip().lower() if has_status and pd.notna(status) else ""

        if last_status in CLOSED_STATUSES:
            # The register's own status field says this risk is done, so trust it
            # regardless of whether it's still being reported in later snapshots.
            trend = "Closed/Resolved"
        elif missing_from_latest:
            if has_status:
                # Status data exists but never said Closed/Resolved, so a risk
                # dropping out of the latest snapshot is unconfirmed, not closed.
                trend = "Dropped (Unconfirmed)"
            else:
                # No status data at all: infer closure from absence.
                trend = "Closed/Resolved"
        else:
            trend = _delta_trend(delta)
        rows.append({
            "risk_id": risk_id,
            "description": description,
            "category": category,
            "first_snapshot": first_date,
            "first_exposure": first_exp,
            "last_snapshot": last_date,
            "last_exposure": last_exp,
            "delta": delta,
            "trend": trend,
        })
    return pd.DataFrame(rows).sort_values("delta", ascending=False).reset_index(drop=True)


def mitigation_effectiveness(snapshots: pd.DataFrame) -> pd.DataFrame:
    """For risks with a mitigation due date, compare avg exposure before vs after it.

    Only snapshots where the risk is open count. A risk closed before it was
    scored again after its due date gets the verdict "Closed": closing it may
    mean the mitigation worked or that the risk simply passed, and the scores
    can't say which.
    """
    by_risk = snapshots.groupby("risk_id", sort=True)
    # Use the most recently recorded due date, not the earliest: a later
    # reschedule of the mitigation deadline should not be silently ignored.
    # (GroupBy.last skips missing values, so this is the last recorded one.)
    due = by_risk["mitigation_due_date"].last().dropna()
    descriptions = snapshots.drop_duplicates("risk_id", keep="first").set_index("risk_id")["description"]

    is_open = _is_open(snapshots)
    last_rows = snapshots.sort_values("snapshot_date", kind="stable").drop_duplicates("risk_id", keep="last")
    closed_ids = set(last_rows.loc[~is_open[last_rows.index], "risk_id"])
    # Not .map(due): that raises TypeError when no risk has a due date.
    row_due = pd.Series(due.reindex(snapshots["risk_id"]).to_numpy(), index=snapshots.index)
    before = snapshots[is_open & (snapshots["snapshot_date"] < row_due)].groupby("risk_id")["exposure"].mean()
    # Strictly after: a snapshot dated exactly on the due date has zero
    # elapsed observation time and shouldn't count as post-mitigation.
    after = snapshots[is_open & (snapshots["snapshot_date"] > row_due)].groupby("risk_id")["exposure"].mean()

    rows = []
    for risk_id, due_date in due.items():
        avg_before = before.get(risk_id, float("nan"))
        avg_after = after.get(risk_id, float("nan"))
        # "Too early" means no snapshots on one side of the due date at all,
        # not an average that happens to be missing.
        if risk_id not in before.index or risk_id not in after.index:
            verdict = "Closed" if risk_id in closed_ids else "Too early to assess"
        elif avg_after < avg_before:
            verdict = "Effective"
        elif avg_after > avg_before:
            verdict = "Ineffective"
        else:
            verdict = "Held Steady"
        rows.append({
            "risk_id": risk_id,
            "description": descriptions[risk_id],
            "mitigation_due_date": due_date,
            "avg_exposure_before": avg_before,
            "avg_exposure_after": avg_after,
            "verdict": verdict,
        })
    return pd.DataFrame(rows, columns=["risk_id", "description", "mitigation_due_date", "avg_exposure_before",
                                       "avg_exposure_after", "verdict"])


class _CohortExposure(NamedTuple):
    """Raw and churn-controlled exposure totals at the first/last snapshot dates.

    Computed together in one pass over `snapshots` so risk_trajectory_score
    doesn't have to re-derive the same first/last-date filtering twice.
    """
    shared_ids: set
    first_total: float
    last_total: float
    pct_change: float
    shared_first_total: float
    shared_last_total: float
    shared_pct_change: float


def _shared_cohort_exposure(snapshots: pd.DataFrame) -> _CohortExposure:
    """Total open exposure at the first and last snapshot dates: both the raw
    (all risks open at that date) and the churn-controlled (risks open at
    BOTH dates) versions, plus the percent change for each.

    Isolates the churn-control logic used by risk_trajectory_score: the raw
    portfolio totals move whenever risks are added to or dropped from the
    register, which isn't the same thing as existing risks getting better or
    worse. Scoring the trend only over risks open at BOTH the earliest
    and latest snapshot dates means register growth/shrinkage can't
    masquerade as a real trajectory change. Closing a risk counts as it
    leaving the register, so it moves the raw total but not the trend.
    """
    first_date = snapshots["snapshot_date"].min()
    last_date = snapshots["snapshot_date"].max()
    is_open = _is_open(snapshots)
    first_snap = snapshots[is_open & (snapshots["snapshot_date"] == first_date)]
    last_snap = snapshots[is_open & (snapshots["snapshot_date"] == last_date)]

    first_total = first_snap["exposure"].sum()
    last_total = last_snap["exposure"].sum()
    pct_change = (last_total - first_total) / first_total * 100 if first_total else 0.0

    shared_ids = set(first_snap["risk_id"]) & set(last_snap["risk_id"])
    shared_first_total = first_snap.loc[first_snap["risk_id"].isin(shared_ids), "exposure"].sum()
    shared_last_total = last_snap.loc[last_snap["risk_id"].isin(shared_ids), "exposure"].sum()
    shared_pct_change = (
        (shared_last_total - shared_first_total) / shared_first_total * 100
        if shared_first_total
        else 0.0
    )
    return _CohortExposure(shared_ids, first_total, last_total, pct_change,
                            shared_first_total, shared_last_total, shared_pct_change)


def risk_trajectory_score(effectiveness: pd.DataFrame, snapshots: pd.DataFrame) -> dict:
    """Score the register's direction from 0 to 100, in two halves of 50.

    Exposure trend: 50, less 1.5 points for each percent that exposure on the
    risks open in both the first and last snapshots has risen (floor 0; flat
    or falling exposure keeps all 50), or a neutral 25 when fewer than
    MIN_SHARED_RISKS risks are open in both. Mitigation effectiveness: 50 times
    the share of assessable mitigations judged Effective, or a neutral 25 when
    none can be assessed.

    The equal split, the 1.5 multiplier, the neutral 25 and the minimum of
    three shared risks are the author's assumptions, not a published standard.
    """
    cohort = _shared_cohort_exposure(snapshots)
    trend_assessable = len(cohort.shared_ids) >= MIN_SHARED_RISKS
    trend_score = max(0.0, 50.0 - max(0.0, cohort.shared_pct_change) * 1.5) if trend_assessable else 25.0

    assessable = effectiveness[effectiveness["verdict"].isin(ASSESSED_VERDICTS)]
    effective_count = (assessable["verdict"] == "Effective").sum()
    mitigation_score = (
        50.0 * effective_count / len(assessable) if len(assessable) else 25.0  # neutral if none assessable
    )

    total = trend_score + mitigation_score
    return {
        "first_total_exposure": cohort.first_total,
        "last_total_exposure": cohort.last_total,
        "exposure_pct_change": round(cohort.pct_change, 1),
        "shared_risk_count": len(cohort.shared_ids),
        "shared_first_exposure": cohort.shared_first_total,
        "shared_last_exposure": cohort.shared_last_total,
        "shared_exposure_pct_change": round(cohort.shared_pct_change, 1),
        "trend_assessable": trend_assessable,
        "trend_score": round(trend_score, 1),
        "mitigation_score": round(mitigation_score, 1),
        "total_score": round(max(0.0, min(100.0, total)), 1),
        "assessable_mitigations": len(assessable),
        "effective_mitigations": int(effective_count),
    }

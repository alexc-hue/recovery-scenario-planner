"""Earned value, schedule, and risk metrics for the project controls dashboard.

Vendored unchanged from github.com/alexc-hue/project-controls-dashboard
(src/metrics.py) so this engine is self-contained and runnable without
cloning that repo alongside it. See that repo for the original context,
tests, and standalone CLI.
"""

from __future__ import annotations

import pandas as pd

# Risk and change statuses this tool compares against. Matching ignores case
# and surrounding whitespace; any other status is kept as written.
STATUSES = ("Open", "Mitigating", "Closed", "Approved", "Pending", "Rejected")
_CANONICAL_STATUS = {status.casefold(): status for status in STATUSES}


def _tidy_status(value):
    if not isinstance(value, str):
        return value
    text = value.strip()
    return _CANONICAL_STATUS.get(text.casefold(), text)


def normalise_status(status: pd.Series) -> pd.Series:
    """Status labels with surrounding whitespace removed, and "closed",
    " Approved" and the like written as the canonical label, so a hand-typed
    variant is counted like the rest. Missing values stay missing."""
    return status.map(_tidy_status)


def load_timeseries(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["period_label"] = pd.to_datetime(df["period_label"], format="%Y-%m")
    return df.sort_values("period").reset_index(drop=True)


def actuals_only(df: pd.DataFrame) -> pd.DataFrame:
    """Rows up to and including the current status date (where EV/AC are known)."""
    return df.dropna(subset=["earned_value_cum", "actual_cost_cum"]).copy()


def add_performance_indices(df: pd.DataFrame) -> pd.DataFrame:
    """Attach SPI/CPI/SV/CV computed at each reported period (cumulative basis)."""
    out = df.copy()
    out["sv"] = out["earned_value_cum"] - out["planned_value_cum"]
    out["cv"] = out["earned_value_cum"] - out["actual_cost_cum"]
    # Guard zero PV/AC the same way project_summary guards zero (bac - ac) for
    # tcpi: a zero denominator can't yield a meaningful index, so report NaN
    # instead of letting it silently become inf/-inf.
    out["spi"] = out["earned_value_cum"] / out["planned_value_cum"].replace(0, float("nan"))
    out["cpi"] = out["earned_value_cum"] / out["actual_cost_cum"].replace(0, float("nan"))
    return out


def project_summary(df: pd.DataFrame, bac: float) -> dict:
    """Headline EVM figures as of the latest period with actuals.

    EAC is BAC / CPI, the standard CPI-based estimate: it assumes the cost
    efficiency to date holds for the remaining work. TCPI is measured against
    BAC, not against the EAC.
    """
    actuals = actuals_only(df)
    if actuals.empty:
        raise ValueError("No period has both earned_value_cum and actual_cost_cum populated yet")
    latest = add_performance_indices(actuals).iloc[-1]

    pv, ev, ac = latest["planned_value_cum"], latest["earned_value_cum"], latest["actual_cost_cum"]
    spi, cpi = latest["spi"], latest["cpi"]

    # Same NaN-not-inf rule as above. A CPI of 0 (EV 0, AC above 0) has no
    # meaningful EAC, and once AC reaches BAC there is no budget left for
    # TCPI to measure against: the formula would go negative and read as an
    # easy target rather than an unachievable one.
    eac = bac / cpi if pd.notna(cpi) and cpi else float("nan")
    etc = eac - ac
    vac = bac - eac
    tcpi = (bac - ev) / (bac - ac) if bac - ac > 0 else float("nan")

    return {
        "status_period": latest["period_label"].strftime("%Y-%m"),
        "bac": bac,
        "pv": pv,
        "ev": ev,
        "ac": ac,
        "sv": ev - pv,
        # Same zero-denominator guard as spi/cpi above: a zero pv or ev can't
        # yield a meaningful percentage, so report NaN instead of inf/-inf.
        "sv_pct": (ev - pv) / pv * 100 if pv else float("nan"),
        "cv": ev - ac,
        "cv_pct": (ev - ac) / ev * 100 if ev else float("nan"),
        "spi": spi,
        "cpi": cpi,
        "percent_complete": ev / bac * 100 if bac else float("nan"),
        "eac": eac,
        "etc": etc,
        "vac": vac,
        "tcpi": tcpi,
    }


def load_milestones(path: str) -> pd.DataFrame:
    """Milestones with slip in days and a status: On Track (no slip), At Risk
    (1 to 14 days late), Delayed (more than 14 days) or Date Missing.

    The 14-day cut-off is the author's assumption; set it to the tolerance
    your programme uses.
    """
    df = pd.read_csv(path, parse_dates=["planned_date", "current_date"])
    df["slip_days"] = (df["current_date"] - df["planned_date"]).dt.days

    def _status(slip) -> str:
        # A missing planned/current date leaves slip_days as NaN. NaN <=
        # comparisons are always False, so without this explicit branch a
        # missing-date row would silently fall through to "Delayed" instead
        # of being flagged as a data-quality gap.
        if pd.isna(slip):
            return "Date Missing"
        return "On Track" if slip <= 0 else ("At Risk" if slip <= 14 else "Delayed")

    df["milestone_status"] = df["slip_days"].apply(_status)
    return df


def load_risk_register(path: str, status_date: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["mitigation_due_date"])
    df["status"] = normalise_status(df["status"])
    df["exposure"] = df["probability"] * df["impact"]
    status_dt = pd.Timestamp(status_date)
    df["overdue"] = (df["status"] != "Closed") & (df["mitigation_due_date"] < status_dt)
    return df.sort_values("exposure", ascending=False).reset_index(drop=True)


def load_change_register(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["date_raised"])
    df["status"] = normalise_status(df["status"])
    return df.sort_values("cost_impact", ascending=False).reset_index(drop=True)


def change_impact_summary(changes: pd.DataFrame, bac: float) -> dict:
    """Cost/schedule impact of the change register, split approved vs pending.

    Reported alongside the EVM summary, not fed back into CPI/EAC: this keeps
    performance variance (how well the work is being executed) separate from
    scope-change variance (how much the baseline itself has moved), which is
    the distinction a change register is actually for.
    """
    status = normalise_status(changes["status"])
    approved = changes[status == "Approved"]
    pending = changes[status == "Pending"]
    approved_cost = approved["cost_impact"].sum()
    return {
        "approved_cost_impact": approved_cost,
        "approved_schedule_days": int(approved["schedule_impact_days"].sum()),
        "revised_budget": bac + approved_cost,
        "pending_count": len(pending),
        "pending_cost_exposure": pending["cost_impact"].sum(),
        "pending_schedule_exposure_days": int(pending["schedule_impact_days"].sum()),
    }


def forecast_completion_date(spi: float | None, project_start: str, planned_finish: str) -> pd.Timestamp | None:
    """Simple SPI-based forecast: stretch the whole planned duration, from
    project_start to planned_finish, by 1/SPI (planned duration / SPI), and
    count it from project_start.

    Returns None (not yet forecastable) if SPI is missing, NaN, zero, or
    negative. A zero or negative SPI has no meaningful "stretch factor"
    and would otherwise forecast a finish date before project_start, rather
    than raising ZeroDivisionError.
    """
    if spi is None or pd.isna(spi) or spi <= 0:
        return None
    start = pd.Timestamp(project_start)
    planned_end = pd.Timestamp(planned_finish)
    forecast = start + (planned_end - start) / spi
    # Round to the nearest whole day: the division above leaves a fractional
    # day that would otherwise floor-truncate wherever this is rendered as a
    # date, silently shifting the displayed forecast a day earlier.
    return forecast.round("D")

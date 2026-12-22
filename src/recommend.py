"""Decision-rule table: rank the three canned interventions against a given
programme status (SPI/CPI, critical-path delay, top risk exposure).

Not a model, not ML. Every scenario gets a 0-100 fit score built from three
named, capped components:

  - Recovery   (0-40): how much of the delay this option actually buys back.
  - Cost       (0-30): what the option costs in total, late days included,
                        above the cheapest option, as a share of a CPI-linked
                        spending ceiling.
  - Risk      (0-30): how much headroom is left inside a risk-tolerance band.

One further rule sits on top: accepting the delay when SPI is already below
0.90 gets a flat penalty, so that taking on more slip in a programme already at
risk is surfaced rather than chosen by default.

The weights, spend ceilings, risk tolerance, SPI floor and penalty are the
author's assumptions, not a published standard. Set them to your sponsor's own
tolerances.

Which option comes first depends on what a late day costs, so rank_scenarios
takes that as an input and ranking_by_late_day_cost shows where the answer
changes.
"""

from __future__ import annotations

from engines.formatting import money
from src.interventions import ScenarioResult

RISK_TOLERANCE_PCT = 0.30       # exposure can rise up to this share before the risk component hits zero
SPI_FLOOR = 0.90                # SPI below this counts as already at risk
DO_NOTHING_SPI_PENALTY = 15.0   # flat penalty applied to accepting the delay when SPI is below the floor


def _cost_ceiling(cpi: float) -> float:
    """How much a sponsor at this cost performance would plausibly tolerate spending on recovery.

    A banded rule: the worse CPI already is, the less appetite there
    is to spend more money buying back schedule.
    """
    if cpi >= 0.95:
        return 20000.0
    if cpi >= 0.85:
        return 10000.0
    return 4000.0


def total_cost(scenario: ScenarioResult, late_day_cost: float) -> float:
    """What the option costs to carry out, plus the days it still finishes late."""
    return scenario.cost_impact + max(0, scenario.slip_days) * late_day_cost


def score_scenario(
    scenario: ScenarioResult, slip_before: int, spi: float, cpi: float, baseline_exposure: float,
    late_day_cost: float = 0.0, cheapest_total: float = 0.0,
) -> dict:
    recovery = 40.0 * max(0.0, min(1.0, scenario.days_recovered / slip_before)) if slip_before else 0.0

    # Measured from the cheapest option, so accepting the delay pays for its
    # late days like the others do. With a late day at $0 this is the option's
    # own cost.
    ceiling = _cost_ceiling(cpi)
    extra_cost = total_cost(scenario, late_day_cost) - cheapest_total
    cost_component = 30.0 * max(0.0, 1.0 - extra_cost / ceiling)

    risk_increase_pct = (
        (scenario.risk_exposure - baseline_exposure) / baseline_exposure if baseline_exposure else 0.0
    )
    risk_component = 30.0 * max(0.0, 1.0 - max(0.0, risk_increase_pct) / RISK_TOLERANCE_PCT)

    total = recovery + cost_component + risk_component
    penalty_applied = False
    if scenario.name == "do_nothing" and spi < SPI_FLOOR:
        total = max(0.0, total - DO_NOTHING_SPI_PENALTY)
        penalty_applied = True

    return {
        "name": scenario.name,
        "label": scenario.label,
        "recovery_component": round(recovery, 1),
        "cost_component": round(cost_component, 1),
        "risk_component": round(risk_component, 1),
        "spi_penalty_applied": penalty_applied,
        "total_score": round(min(100.0, total), 1),
        "rationale": scenario.rationale,
    }


def rank_scenarios(
    scenarios: list[ScenarioResult], slip_before: int, spi: float, cpi: float, baseline_exposure: float,
    late_day_cost: float,
) -> list[dict]:
    cheapest = min(total_cost(s, late_day_cost) for s in scenarios)
    scored = [score_scenario(s, slip_before, spi, cpi, baseline_exposure, late_day_cost, cheapest) for s in scenarios]
    return sorted(scored, key=lambda r: r["total_score"], reverse=True)


def ranking_by_late_day_cost(
    scenarios: list[ScenarioResult], slip_before: int, spi: float, cpi: float, baseline_exposure: float,
    up_to: int, step: int = 50,
) -> list[tuple[int, int, str]]:
    """(from, to, label of the first-ranked option) for a late day costing $0 to `up_to`, in steps of `step`."""
    bands: list[tuple[int, int, str]] = []
    for cost in range(0, up_to + 1, step):
        first = rank_scenarios(scenarios, slip_before, spi, cpi, baseline_exposure, cost)[0]["label"]
        if bands and bands[-1][2] == first:
            bands[-1] = (bands[-1][0], cost, first)
        else:
            bands.append((cost, cost, first))
    return bands


def print_late_day_bands(bands: list[tuple[int, int, str]]) -> None:
    print("WHICH OPTION COMES FIRST, BY WHAT A LATE DAY COSTS")
    for i, (low, high, label) in enumerate(bands):
        last = i == len(bands) - 1
        span = f"{money(low)} and up" if last else f"{money(low)} to {money(high)}"
        print(f"   {span:22}{label}" + (f" (checked to {money(high)})" if last else ""))


def print_recommendation(
    ranked: list[dict], spi: float, cpi: float, slip_before: int, baseline_exposure: float, late_day_cost: float,
) -> None:
    print("=" * 68)
    print("RECOVERY OPTION RANKING")
    print(
        f"Current status: SPI {spi:.2f}  CPI {cpi:.2f}  "
        f"critical-path delay {slip_before:+d}d  "
        f"open risk exposure {baseline_exposure:.0f}"
    )
    print(f"A late day is taken to cost {money(late_day_cost)}")
    print("=" * 68)
    print()
    for i, r in enumerate(ranked, start=1):
        print(f"{i}. {r['label']}  -  Fit score {r['total_score']}/100")
        print(
            f"   Recovery {r['recovery_component']}/40   "
            f"Cost {r['cost_component']}/30   "
            f"Risk {r['risk_component']}/30"
            + ("   (SPI penalty applied)" if r["spi_penalty_applied"] else "")
        )
        print(f"   {r['rationale']}")
        print()

    top = ranked[0]
    print(f"RECOMMENDATION at {money(late_day_cost)} a late day: {top['label']} (fit score {top['total_score']}/100).")

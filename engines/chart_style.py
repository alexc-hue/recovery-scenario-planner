"""Standardized chart color system and chrome (categorical series).

CHART_BG/INK/GRID/SERIES_1 and apply_chrome() stay identical across every
github.com/alexc-hue project-controls repo; each repo adds only the extra
constants its own output uses, so files diverge beyond that shared core by
design. Each repo carries its own copy so it stays independently cloneable and
runnable on its own. project-controls-dashboard is the canonical source for the shared
core: update it there first, then re-sync the rest.
"""

from __future__ import annotations

CHART_BG = "#fcfcfb"
INK = "#10182b"
GRID = "#e1e0d9"
SERIES_1 = "#2a78d6"
SERIES_2 = "#eb6834"
SERIES_3 = "#1baf7a"


def apply_chrome(fig, axes) -> None:
    """Apply the standardized chart chrome (background and ink colors) to a figure."""
    fig.patch.set_facecolor(CHART_BG)
    if hasattr(axes, "flatten"):
        axes = axes.flatten().tolist()
    elif not isinstance(axes, (list, tuple)):
        axes = [axes]
    for ax in axes:
        ax.set_facecolor(CHART_BG)
        ax.title.set_color(INK)
        ax.xaxis.label.set_color(INK)
        ax.yaxis.label.set_color(INK)
        ax.tick_params(colors=INK)
        for spine in ax.spines.values():
            spine.set_color(INK)

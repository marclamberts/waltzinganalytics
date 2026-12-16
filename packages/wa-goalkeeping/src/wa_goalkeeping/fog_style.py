"""Waltzing Analytics Fog Design System for matplotlib figures."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

# Exact Waltzing Analytics Fog Palette
CANVAS = "#E4EAEB"
CARD = "#F3F6F7"
INK = "#172125"
MUTED = "#5C6D73"
MUTED2 = "#7C8C91"
HAIR = "#C6D0D2"
CORAL = "#D96B43"
STEEL = "#3E6B82"
SAGE = "#3A7D5C"
GOLD = "#C28B37"

SANS = ["DejaVu Sans", "Arial", "Helvetica"]
SERIF = ["DejaVu Serif", "Georgia", "Times New Roman"]

FOG_DIV_CMAP = LinearSegmentedColormap.from_list("wa_fog_div", [CORAL, "#F2DFD8", CARD, "#CBE0D5", SAGE])
FOG_SEQ_CMAP = LinearSegmentedColormap.from_list("wa_fog_seq", [CORAL, "#E8B49A", "#E9ECEC", "#8DB3C4", STEEL])


def apply_fog_rc() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": CANVAS,
            "axes.facecolor": CARD,
            "axes.edgecolor": HAIR,
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "grid.color": HAIR,
            "font.family": "sans-serif",
            "font.sans-serif": SANS,
        }
    )


def draw_fog_chrome(
    fig: Figure,
    eyebrow: str,
    title: str,
    subtitle: str,
    source: str,
    author: str = "MARC LAMBERTS",
) -> None:
    """Draw the signature Waltzing Analytics Fog masthead and footer on `fig`."""
    today_str = dt.date.today().strftime("%d-%m-%Y")

    # Masthead (top-left)
    fig.text(0.045, 0.945, eyebrow.upper(), fontsize=9.5, fontweight="bold", color=CORAL, family="sans-serif")
    fig.text(0.045, 0.902, title, fontsize=20, fontweight="bold", color=INK, family="serif")
    fig.text(0.045, 0.870, subtitle, fontsize=10, color=MUTED, family="sans-serif")

    # WA Monogram (top-right)
    fig.text(0.835, 0.928, "WA", fontsize=19, fontweight="normal", color=CORAL, ha="right", family="sans-serif")
    fig.add_artist(plt.Line2D([0.845, 0.845], [0.915, 0.955], color=HAIR, linewidth=1.2, transform=fig.transFigure))
    fig.text(0.955, 0.943, "WALTZING ANALYTICS", fontsize=9, fontweight="bold", color=INK, ha="right")
    fig.text(0.955, 0.922, author.upper(), fontsize=8, color=MUTED, ha="right")

    # Top hairline rule
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.852, 0.852], color=HAIR, linewidth=1.0, transform=fig.transFigure))

    # Bottom hairline rule & footer
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.055, 0.055], color=HAIR, linewidth=1.0, transform=fig.transFigure))
    fig.text(0.045, 0.028, source, fontsize=8.5, color=MUTED)
    fig.text(0.955, 0.028, f"Marc Lamberts | Created on {today_str}", fontsize=8.5, color=MUTED, ha="right")

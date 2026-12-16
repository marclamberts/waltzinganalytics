"""Generate 4 additional Waltzing Analytics Fog visuals for Eredivisie GK & xSave scouting."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from mplsoccer import VerticalPitch

from wa_goalkeeping.fog_style import (
    CANVAS,
    CARD,
    CORAL,
    HAIR,
    INK,
    MUTED,
    MUTED2,
    SAGE,
    STEEL,
    apply_fog_rc,
    draw_fog_chrome,
)

BASE_DIR = Path(__file__).resolve().parent / "output"
XSAVE_DIR = BASE_DIR / "xsave"
DL_XSAVE_DIR = Path("/Users/marclamberts/Downloads/Eredivisie_GK_Models/xsave")
PITCH_BG = "#DEE5E7"
PITCH_LINE = "#A9B7BB"
SOURCE_XSAVE = "Source: Opta Scoresway Event Data · Eredivisie 2026-27 (n=1,371 on-target shots) · xSave Calibrated Ensemble."
SOURCE_5P = "Source: Opta Scoresway Event Data · Eredivisie 2026-27 (134 matches) · 5 Expected-Model Pillars."


def _clean_ax(ax: plt.Axes) -> None:
    ax.set_facecolor(CARD)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(HAIR)
    ax.tick_params(colors=MUTED, labelsize=8.5, length=3)


def plot_05_difficulty_vs_overperf(gk_df: pd.DataFrame, out_dir: Path) -> None:
    gk_q = gk_df[gk_df["shots_faced"] >= 20].copy().reset_index(drop=True)

    fig = plt.figure(figsize=(12.8, 7.8), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · SHOT DIFFICULTY VS PERFORMANCE",
        title="Shot Difficulty Faced vs Save% Above Expected",
        subtitle="Average PSxG per shot faced (x-axis) vs Save% minus xSave% (y-axis) · Bubble size = Shots on Target · Min 20 SoT",
        source=SOURCE_XSAVE,
    )

    ax = fig.add_axes([0.08, 0.13, 0.86, 0.68])
    _clean_ax(ax)

    x = gk_q["PSxG_per_shot"] * 100.0
    y = gk_q["Save_pct_above_exp"]
    mean_x = float(x.mean())

    ax.axvline(mean_x, color=MUTED2, linestyle="--", linewidth=1.1, zorder=1)
    ax.axhline(0.0, color=INK, linestyle="-", linewidth=1.0, zorder=1)
    ax.grid(True, linestyle=":", alpha=0.65, zorder=0)

    sc = ax.scatter(
        x,
        y,
        s=np.clip(gk_q["shots_faced"] * 4.5, 60, 420),
        c=gk_q["GSAA"],
        cmap="RdYlGn",
        vmin=-6.5,
        vmax=6.5,
        edgecolors=INK,
        linewidth=0.9,
        alpha=0.9,
        zorder=3,
    )
    cbar = fig.colorbar(sc, ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("Total GSAA (Goals Prevented)", fontsize=8.8, color=MUTED)
    cbar.ax.tick_params(labelsize=8, colors=MUTED)

    # Simple greedy label placement to prevent overlaps
    coords = list(zip(x.values, y.values))
    offsets = []
    for i, (xi, yi) in enumerate(coords):
        dx_pt, dy_pt = 0, (9 if yi >= 0 else -12)
        for j in range(i):
            xj, yj = coords[j]
            if abs(xi - xj) < 1.2 and abs(yi - yj) < 1.8:
                dy_pt = -13 if offsets[j][1] > 0 else 10
        offsets.append((dx_pt, dy_pt))

    for (_, r), (dx_pt, dy_pt) in zip(gk_q.iterrows(), offsets):
        xi = r["PSxG_per_shot"] * 100.0
        yi = r["Save_pct_above_exp"]
        ax.annotate(
            r["gk_name"],
            (xi, yi),
            xytext=(dx_pt, dy_pt),
            textcoords="offset points",
            ha="center",
            fontsize=8.0,
            fontweight="bold" if abs(r["GSAA"]) >= 4.0 else "normal",
            color=INK,
            zorder=4,
        )

    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    ax.set_ylim(ylim[0] - 1.8, ylim[1] + 2.4)
    ylim = ax.get_ylim()
    ax.text(xlim[1] - 0.3, ylim[1] - 0.4, "HARD SHOTS + ELITE SAVING", ha="right", va="top", fontsize=8, fontweight="bold", color=SAGE)
    ax.text(xlim[0] + 0.3, ylim[1] - 0.4, "EASIER SHOTS + OUTPERFORMING", ha="left", va="top", fontsize=8, fontweight="bold", color=STEEL)
    ax.text(xlim[1] - 0.3, ylim[0] + 0.4, "HARD SHOTS + UNDERPERFORMING", ha="right", va="bottom", fontsize=8, fontweight="bold", color=CORAL)

    ax.set_xlabel("Average Shot Difficulty Faced (PSxG / SoT, %)", fontsize=9.5, color=MUTED)
    ax.set_ylabel("Save % Above Expected (Save% - xSave%)", fontsize=9.5, color=MUTED)
    fig.savefig(out_dir / "05_xsave_difficulty_vs_overperf_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_06_pitch_shotmap(shots_df: pd.DataFrame, out_dir: Path) -> None:
    fig = plt.figure(figsize=(13.33, 7.6), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · SPATIAL SHOT-STOPPING",
        title="Best Saves vs Costliest Goals — Pitch Origins",
        subtitle="Top 60 toughest saves (lowest xSave, green) vs Top 60 costliest goals conceded (highest xSave, coral) · Opta 100x100 pitch",
        source=SOURCE_XSAVE,
    )

    # Left: Best Saves (lowest xSave among is_saved == 1)
    # Right: Costliest Goals (highest xSave among is_goal == 1)
    best_saves = shots_df[shots_df["is_saved"] == 1].nsmallest(60, "xSave")
    costly_goals = shots_df[shots_df["is_goal"] == 1].nlargest(60, "xSave")

    pitch = VerticalPitch(
        pitch_type="opta",
        half=True,
        pitch_color=PITCH_BG,
        line_color=PITCH_LINE,
        linewidth=1.1,
        goal_type="box",
    )

    ax1 = fig.add_axes([0.05, 0.11, 0.43, 0.69])
    pitch.draw(ax=ax1)
    ax1.set_facecolor(CANVAS)
    # Opta VerticalPitch maps x->vertical, y->horizontal
    pitch.scatter(
        best_saves["x"],
        best_saves["y"],
        s=(1.0 - best_saves["xSave"]) * 160 + 25,
        c=SAGE,
        alpha=0.72,
        edgecolors=INK,
        linewidth=0.6,
        ax=ax1,
        zorder=3,
    )
    ax1.set_title("TOP 60 TOUGHEST SAVES (LOWEST XSAVE)", fontsize=10, fontweight="bold", color=INK, pad=6)

    ax2 = fig.add_axes([0.52, 0.11, 0.43, 0.69])
    pitch.draw(ax=ax2)
    ax2.set_facecolor(CANVAS)
    pitch.scatter(
        costly_goals["x"],
        costly_goals["y"],
        s=costly_goals["xSave"] * 160 + 25,
        c=CORAL,
        alpha=0.72,
        edgecolors=INK,
        linewidth=0.6,
        ax=ax2,
        zorder=3,
    )
    ax2.set_title("TOP 60 COSTLIEST GOALS (HIGHEST XSAVE)", fontsize=10, fontweight="bold", color=INK, pad=6)

    fig.savefig(out_dir / "06_xsave_pitch_shotmap_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_07_top6_radar_grid(qual_df: pd.DataFrame, out_dir: Path) -> None:
    top6 = qual_df.head(6).copy().reset_index(drop=True)
    pillars = [
        ("Rating_ShotStopping", "Shot-Stop"),
        ("Rating_ReboundControl", "Rebound"),
        ("Rating_1v1", "1v1"),
        ("Rating_Sweeping", "Sweeping"),
        ("Rating_Claiming", "Claiming"),
    ]
    labels = [p[1] for p in pillars]
    cols = [p[0] for p in pillars]
    n_vars = len(labels)
    angles = np.linspace(0, 2 * np.pi, n_vars, endpoint=False).tolist()
    angles += angles[:1]

    fig = plt.figure(figsize=(13.33, 8.2), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · 5-PILLAR FINGERPRINTS",
        title="Top 6 Goalkeepers — Five-Model Pillar Profiles",
        subtitle="Calibrated 0-100 ratings across xSave, xRebound, x1v1, xSweep & xClaim (Min 270 mins)",
        source=SOURCE_5P,
    )

    # 2x3 polar subplots with generous vertical gap so titles never collide with top labels
    positions = [
        [0.06, 0.50, 0.27, 0.24],
        [0.37, 0.50, 0.27, 0.24],
        [0.68, 0.50, 0.27, 0.24],
        [0.06, 0.11, 0.27, 0.24],
        [0.37, 0.11, 0.27, 0.24],
        [0.68, 0.11, 0.27, 0.24],
    ]

    for idx, r in top6.iterrows():
        ax = fig.add_axes(positions[idx], polar=True)
        ax.set_facecolor(CARD)
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_ylim(30, 100)
        ax.set_yticks([50, 70, 90])
        ax.set_yticklabels(["50", "70", "90"], fontsize=6.5, color=MUTED2)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(labels, fontsize=7.8, fontweight="bold", color=INK)
        ax.tick_params(axis="x", pad=4)
        ax.grid(color=HAIR, linewidth=0.7)
        ax.spines["polar"].set_color(HAIR)

        vals = [float(r[c]) for c in cols]
        vals += vals[:1]
        color = STEEL if idx % 2 == 0 else SAGE
        ax.plot(angles, vals, color=color, linewidth=2.0)
        ax.fill(angles, vals, color=color, alpha=0.22)
        ax.set_title(
            f"#{int(r['Rank_Qualified'])} {r['gk_name']} · {r['Overall_GK_Rating']:.1f}  ({r['Archetype']})",
            fontsize=8.6,
            fontweight="bold",
            color=INK,
            pad=16,
        )

    fig.savefig(out_dir / "07_gk_5pillar_radar_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_08_sweeping_vs_claiming_fog(qual_df: pd.DataFrame, out_dir: Path) -> None:
    fig = plt.figure(figsize=(12.8, 7.8), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · BOX COMMAND & PROACTIVITY",
        title="Proactive Sweeping vs Aerial Box Claiming",
        subtitle="Sweeps Above Expected per 90 (xSweep) vs Clean Claims Above Expected per 90 (xClaim) · Min 270 mins",
        source=SOURCE_5P,
    )

    ax = fig.add_axes([0.08, 0.13, 0.86, 0.68])
    _clean_ax(ax)

    x = qual_df["Sweeps_Above_Exp_p90"]
    y = qual_df["Clean_Claims_Above_Exp_p90"]
    ax.axvline(0.0, color=INK, linewidth=1.0, zorder=1)
    ax.axhline(0.0, color=INK, linewidth=1.0, zorder=1)
    ax.grid(True, linestyle=":", alpha=0.65, zorder=0)

    sc = ax.scatter(
        x,
        y,
        s=np.clip(qual_df["minutes"] * 0.22, 60, 380),
        c=qual_df["Overall_GK_Rating"],
        cmap="YlGnBu",
        vmin=50,
        vmax=88,
        edgecolors=INK,
        linewidth=0.9,
        alpha=0.9,
        zorder=3,
    )
    cbar = fig.colorbar(sc, ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("Overall GK Rating (0-100)", fontsize=8.8, color=MUTED)
    cbar.ax.tick_params(labelsize=8, colors=MUTED)

    coords8 = list(zip(x.values, y.values))
    offsets8 = []
    for i, (xi, yi) in enumerate(coords8):
        dx_pt, dy_pt = 0, 8
        for j in range(i):
            xj, yj = coords8[j]
            if abs(xi - xj) < 0.12 and abs(yi - yj) < 0.10:
                dy_pt = -12 if offsets8[j][1] > 0 else 9
        offsets8.append((dx_pt, dy_pt))

    for (_, r), (dx_pt, dy_pt) in zip(qual_df.iterrows(), offsets8):
        ax.annotate(
            r["gk_name"],
            (r["Sweeps_Above_Exp_p90"], r["Clean_Claims_Above_Exp_p90"]),
            xytext=(dx_pt, dy_pt),
            textcoords="offset points",
            ha="center",
            fontsize=7.8,
            fontweight="bold" if r["Overall_GK_Rating"] >= 77 else "normal",
            color=INK,
            zorder=4,
        )

    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    ax.set_ylim(ylim[0] - 0.08, ylim[1] + 0.14)
    ylim = ax.get_ylim()
    ax.text(xlim[1] - 0.03, ylim[1] - 0.02, "SWEEPER + AERIAL COMMANDER", ha="right", va="top", fontsize=8, fontweight="bold", color=SAGE)
    ax.text(xlim[0] + 0.03, ylim[1] - 0.02, "AERIAL COMMANDER (STAY-AT-HOME)", ha="left", va="top", fontsize=8, fontweight="bold", color=STEEL)
    ax.text(xlim[1] - 0.03, ylim[0] + 0.02, "PROACTIVE SWEEPER", ha="right", va="bottom", fontsize=8, fontweight="bold", color=CORAL)

    ax.set_xlabel("Sweeps Above Expected per 90 (xSweep)", fontsize=9.5, color=MUTED)
    ax.set_ylabel("Clean Claims Above Expected per 90 (xClaim)", fontsize=9.5, color=MUTED)
    fig.savefig(out_dir / "08_gk_sweeping_vs_claiming_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def main() -> None:
    apply_fog_rc()
    shots_df = pd.read_csv(XSAVE_DIR / "shots_xsave_elite.csv")
    gk_persp = pd.read_csv(XSAVE_DIR / "gk_xsave_perspective.csv")
    qual_df = pd.read_csv(BASE_DIR / "eredivisie_gk_ratings_qualified.csv")

    plot_05_difficulty_vs_overperf(gk_persp, XSAVE_DIR)
    plot_06_pitch_shotmap(shots_df, XSAVE_DIR)
    plot_07_top6_radar_grid(qual_df, XSAVE_DIR)
    plot_08_sweeping_vs_claiming_fog(qual_df, XSAVE_DIR)

    DL_XSAVE_DIR.mkdir(parents=True, exist_ok=True)
    for fn in (
        "05_xsave_difficulty_vs_overperf_fog.png",
        "06_xsave_pitch_shotmap_fog.png",
        "07_gk_5pillar_radar_fog.png",
        "08_gk_sweeping_vs_claiming_fog.png",
    ):
        (DL_XSAVE_DIR / fn).write_bytes((XSAVE_DIR / fn).read_bytes())
    print("Generated 4 additional Waltzing Analytics Fog visuals.")


if __name__ == "__main__":
    main()

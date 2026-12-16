"""Generate 3 additional Waltzing Analytics Fog pitch & GK scouting visuals."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from mplsoccer import Pitch, VerticalPitch

from wa_goalkeeping.fog_style import (
    CANVAS,
    CARD,
    CORAL,
    GOLD,
    HAIR,
    INK,
    MUTED,
    SAGE,
    STEEL,
    apply_fog_rc,
    draw_fog_chrome,
)

BASE_DIR = Path(__file__).resolve().parent / "output"
OUT_DIR = BASE_DIR / "xsave"
DL_DIR = Path("/Users/marclamberts/Downloads/Eredivisie_GK_Models/xsave")
PITCH_BG = "#DEE5E7"
PITCH_LINE = "#A9B7BB"
SOURCE_LINE = "Source: Opta Scoresway Event Data · Eredivisie 2026-27 (142 matches) · Waltzing Analytics GK Scouting."


def plot_09_top4_action_pitch_maps(app_json: Path, out_dir: Path) -> None:
    payload = json.loads(app_json.read_text(encoding="utf-8"))
    gks = [g for g in payload["goalkeepers"] if g["minutes"] >= 600][:4]

    fig = plt.figure(figsize=(13.33, 8.0), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · BOX COMMAND & SWEEPING",
        title="Top 4 Goalkeepers — Sweeping, Claiming & Line Action Maps",
        subtitle="Gold = Sweeper · Sage = Claim · Coral = Punch · Steel = Out-of-Box Action · Ink = Smother",
        source=SOURCE_LINE,
    )

    pitch = Pitch(pitch_type="opta", pitch_color=PITCH_BG, line_color=PITCH_LINE, linewidth=1.0, goal_type="box")
    positions = [[0.05, 0.48, 0.43, 0.32], [0.52, 0.48, 0.43, 0.32], [0.05, 0.11, 0.43, 0.32], [0.52, 0.11, 0.43, 0.32]]
    cmap_kind = {"sweep": GOLD, "claim": SAGE, "punch": CORAL, "smother": INK, "oob": STEEL}

    for idx, g in enumerate(gks):
        ax = fig.add_axes(positions[idx])
        pitch.draw(ax=ax)
        ax.set_facecolor(CANVAS)
        acts = g.get("pitch_actions", [])
        for a in acts:
            c = cmap_kind.get(a["kind"], STEEL)
            sz = 42 if a["kind"] in ("sweep", "smother") else 26
            ax.scatter(a["x"], a["y"], s=sz, color=c, alpha=0.82, edgecolors=INK, linewidth=0.45, zorder=3)
        ax.set_title(
            f"{g['gk_name']} ({g.get('tm_club', '')}) · Avg Line {g['avg_gk_action_x_m']:.1f}m · Sweeps AAE {g['Sweeps_Above_Exp']:+.1f}",
            fontsize=9.2,
            fontweight="bold",
            color=INK,
            pad=5,
        )

    fig.savefig(out_dir / "09_gk_action_pitch_profiles_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_10_top4_distribution_vectors(app_json: Path, out_dir: Path) -> None:
    payload = json.loads(app_json.read_text(encoding="utf-8"))
    gks = sorted([g for g in payload["goalkeepers"] if g["minutes"] >= 600], key=lambda x: x["In_Possession_Index"], reverse=True)[:4]

    fig = plt.figure(figsize=(13.33, 8.0), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · DISTRIBUTION & BUILD-UP",
        title="Top 4 Ball-Playing Keepers — Pass Vector Maps",
        subtitle="Steel = Completed Pass · Coral = Incomplete Pass · Sorted by In-Possession Index",
        source=SOURCE_LINE,
    )

    pitch = Pitch(pitch_type="opta", pitch_color=PITCH_BG, line_color=PITCH_LINE, linewidth=1.0, goal_type="box")
    positions = [[0.05, 0.48, 0.43, 0.32], [0.52, 0.48, 0.43, 0.32], [0.05, 0.11, 0.43, 0.32], [0.52, 0.11, 0.43, 0.32]]

    for idx, g in enumerate(gks):
        ax = fig.add_axes(positions[idx])
        pitch.draw(ax=ax)
        ax.set_facecolor(CANVAS)
        for p in g.get("pitch_passes", []):
            col = STEEL if p["ok"] == 1 else CORAL
            al = 0.42 if p["ok"] == 1 else 0.55
            ax.plot([p["x"], p["ex"]], [p["y"], p["ey"]], color=col, alpha=al, linewidth=0.95, zorder=2)
            ax.scatter(p["ex"], p["ey"], s=14, color=col, alpha=0.78, zorder=3)
        ax.set_title(
            f"{g['gk_name']} · In-Poss {g['In_Possession_Index']:.1f} · Pass% {g['pass_pct']:.1f}% (xPass OE {g['xd31_pass_over_exp_pct']:+.1f}%)",
            fontsize=9.0,
            fontweight="bold",
            color=INK,
            pad=5,
        )

    fig.savefig(out_dir / "10_gk_distribution_vectors_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_11_rebounds_and_1v1(csv_path: Path, out_dir: Path) -> None:
    df = pd.read_csv(csv_path)
    q = df[df["minutes"] >= 270].copy().reset_index(drop=True)

    fig = plt.figure(figsize=(12.8, 7.6), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · REBOUND CONTROL & 1V1 DUELS",
        title="Rebound Suppression vs 1-on-1 Duel Dominance",
        subtitle="Dangerous Rebounds Prevented (xRebound) vs 1v1s Won Above Expected (x1v1) · Min 270 mins",
        source=SOURCE_LINE,
    )

    ax = fig.add_axes([0.08, 0.13, 0.85, 0.68])
    ax.set_facecolor(CARD)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(HAIR)
    ax.axvline(0, color=INK, linewidth=1.0, zorder=1)
    ax.axhline(0, color=INK, linewidth=1.0, zorder=1)
    ax.grid(True, linestyle=":", alpha=0.65, zorder=0)

    sc = ax.scatter(
        q["Danger_Rebounds_Prevented"],
        q["OneOnOne_Won_Above_Exp"],
        s=np.clip(q["minutes"] * 0.22, 60, 360),
        c=q["Ball_Control_Index"],
        cmap="YlGnBu",
        vmin=50,
        vmax=88,
        edgecolors=INK,
        linewidth=0.9,
        alpha=0.9,
        zorder=3,
    )
    cbar = fig.colorbar(sc, ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("Ball Control Index (0-100)", fontsize=8.8, color=MUTED)

    for _, r in q.iterrows():
        ax.annotate(
            r["gk_name"],
            (r["Danger_Rebounds_Prevented"], r["OneOnOne_Won_Above_Exp"]),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=8.0,
            fontweight="bold" if r["Ball_Control_Index"] >= 74 else "normal",
            color=INK,
            zorder=4,
        )

    ax.set_xlabel("Dangerous Rebounds Prevented vs Expected (xRebound)", fontsize=9.5, color=MUTED)
    ax.set_ylabel("1v1 Duels & Smothers Won Above Expected (x1v1)", fontsize=9.5, color=MUTED)
    fig.savefig(out_dir / "11_gk_1v1_and_rebounds_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def main() -> None:
    apply_fog_rc()
    app_json = BASE_DIR / "Eredivisie_2026_2027_app_data.json"
    csv_path = BASE_DIR / "Eredivisie_2026_2027_gk_scouting_all.csv"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DL_DIR.mkdir(parents=True, exist_ok=True)

    plot_09_top4_action_pitch_maps(app_json, OUT_DIR)
    plot_10_top4_distribution_vectors(app_json, OUT_DIR)
    plot_11_rebounds_and_1v1(csv_path, OUT_DIR)

    for fn in (
        "09_gk_action_pitch_profiles_fog.png",
        "10_gk_distribution_vectors_fog.png",
        "11_gk_1v1_and_rebounds_fog.png",
    ):
        (DL_DIR / fn).write_bytes((OUT_DIR / fn).read_bytes())
    print("Saved 3 new Fog pitch & scouting visuals.")


if __name__ == "__main__":
    main()

"""Generate diagnostic and scouting visualizations for Eredivisie GK models."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from .models import ModelEvalResult

plt.rcParams.update(
    {
        "figure.facecolor": "#0f1419",
        "axes.facecolor": "#161d26",
        "axes.edgecolor": "#2c3847",
        "axes.labelcolor": "#e6edf3",
        "text.color": "#e6edf3",
        "xtick.color": "#9fb0c0",
        "ytick.color": "#9fb0c0",
        "grid.color": "#242f3d",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    }
)


def generate_all_visuals(
    qual_df: pd.DataFrame,
    evals: list[ModelEvalResult],
    out_dir: Path,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    # 1. Overall GK Rating + 5-Pillar Heatmap
    top = qual_df.head(20).copy()
    p_cols = [
        "Overall_GK_Rating",
        "Rating_ShotStopping",
        "Rating_ReboundControl",
        "Rating_1v1",
        "Rating_Sweeping",
        "Rating_Claiming",
    ]
    p_labels = ["Overall", "Shot-Stop", "Rebound", "1v1", "Sweeping", "Claiming"]
    mat = top[p_cols].values
    ylabels = [f"{r.Rank_Qualified}. {r.gk_name} ({int(r.minutes)}')" for _, r in top.iterrows()]

    fig, ax = plt.subplots(figsize=(11, max(6.5, 0.42 * len(top))))
    sns.heatmap(
        mat,
        annot=True,
        fmt=".1f",
        cmap="RdYlGn",
        vmin=45,
        vmax=92,
        linewidths=0.6,
        linecolor="#0f1419",
        xticklabels=p_labels,
        yticklabels=ylabels,
        cbar_kws={"label": "Rating (0-100)"},
        ax=ax,
    )
    ax.set_title(
        "Eredivisie 2026-27 Goalkeeper Ratings — 5 Expected-Model Pillars (Min 270')",
        fontsize=13,
        fontweight="bold",
        pad=14,
    )
    plt.tight_layout()
    p1 = out_dir / "01_gk_overall_ratings_heatmap.png"
    fig.savefig(p1, dpi=180, bbox_inches="tight")
    plt.close(fig)
    paths.append(p1)

    # 2. Shot-Stopping (GSAA) vs Rebound Control (Danger Rebounds Prevented)
    fig, ax = plt.subplots(figsize=(9.5, 7))
    x = qual_df["GSAA"]
    y = qual_df["Danger_Rebounds_Prevented"]
    ax.axvline(0, color="#5c6f84", linestyle="--", linewidth=1)
    ax.axhline(0, color="#5c6f84", linestyle="--", linewidth=1)
    sc = ax.scatter(
        x,
        y,
        s=np.clip(qual_df["minutes"] * 0.16, 40, 260),
        c=qual_df["Overall_GK_Rating"],
        cmap="viridis",
        edgecolors="#e6edf3",
        linewidth=0.8,
        alpha=0.9,
    )
    for _, r in qual_df.iterrows():
        ax.annotate(
            r["gk_name"],
            (r["GSAA"], r["Danger_Rebounds_Prevented"]),
            xytext=(5, 4),
            textcoords="offset points",
            fontsize=8.5,
            color="#e6edf3",
        )
    cbar = fig.colorbar(sc, ax=ax)
    cbar.set_label("Overall GK Rating")
    ax.set_xlabel("Goals Prevented vs xSave (GSAA = PSxG - Goals Conceded)")
    ax.set_ylabel("Dangerous Rebounds Prevented vs xRebound")
    ax.set_title("Shot-Stopping vs Rebound Control (Eredivisie 2026-27, Out-of-Fold)", fontsize=12, fontweight="bold")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    p2 = out_dir / "02_shotstopping_vs_rebound_control.png"
    fig.savefig(p2, dpi=180, bbox_inches="tight")
    plt.close(fig)
    paths.append(p2)

    # 3. Sweeping vs Aerial Claiming
    fig, ax = plt.subplots(figsize=(9.5, 7))
    x3 = qual_df["Sweeps_Above_Exp_p90"]
    y3 = qual_df["Clean_Claims_Above_Exp_p90"]
    ax.axvline(0, color="#5c6f84", linestyle="--", linewidth=1)
    ax.axhline(0, color="#5c6f84", linestyle="--", linewidth=1)
    sc3 = ax.scatter(
        x3,
        y3,
        s=np.clip(qual_df["minutes"] * 0.16, 40, 260),
        c=qual_df["Rating_1v1"],
        cmap="plasma",
        edgecolors="#e6edf3",
        linewidth=0.8,
        alpha=0.9,
    )
    for _, r in qual_df.iterrows():
        ax.annotate(
            r["gk_name"],
            (r["Sweeps_Above_Exp_p90"], r["Clean_Claims_Above_Exp_p90"]),
            xytext=(5, 4),
            textcoords="offset points",
            fontsize=8.5,
            color="#e6edf3",
        )
    cbar3 = fig.colorbar(sc3, ax=ax)
    cbar3.set_label("1v1 Duel Rating")
    ax.set_xlabel("Sweeps Above Expected per 90 (xSweep)")
    ax.set_ylabel("Clean Claims Above Expected per 90 (xClaim)")
    ax.set_title("Proactive Sweeping vs Aerial Box Command (Eredivisie 2026-27)", fontsize=12, fontweight="bold")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    p3 = out_dir / "03_sweeping_vs_claiming.png"
    fig.savefig(p3, dpi=180, bbox_inches="tight")
    plt.close(fig)
    paths.append(p3)

    # 4. Model Validation Summary (ROC-AUC & Log-Loss Skill Score)
    names = [e.name.split(" (")[0] for e in evals]
    aucs = [e.roc_auc for e in evals]
    ll_skill = [(e.baseline_log_loss - e.log_loss) / e.baseline_log_loss * 100.0 for e in evals]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    y_pos = np.arange(len(names))
    ax1.barh(y_pos, aucs, color="#3b82f6", edgecolor="#93c5fd")
    ax1.axvline(0.5, color="#9ca3af", linestyle="--", linewidth=1)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(names)
    ax1.invert_yaxis()
    ax1.set_xlim(0.45, 0.95)
    ax1.set_xlabel("Out-of-Fold ROC-AUC")
    ax1.set_title("Model Discrimination (ROC-AUC)", fontweight="bold")
    for i, v in enumerate(aucs):
        ax1.text(v + 0.008, i, f"{v:.3f}", va="center", fontsize=9)

    ax2.barh(y_pos, ll_skill, color="#10b981", edgecolor="#6ee7b7")
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([""] * len(names))
    ax2.invert_yaxis()
    ax2.set_xlabel("Log-Loss Improvement vs Base Rate (%)")
    ax2.set_title("Calibration Skill Score", fontweight="bold")
    for i, v in enumerate(ll_skill):
        ax2.text(v + 0.4, i, f"+{v:.1f}%", va="center", fontsize=9)

    fig.suptitle("Eredivisie 2026-27 Goalkeeping Models — Out-of-Fold Validation", fontsize=13, fontweight="bold")
    plt.tight_layout()
    p4 = out_dir / "04_model_validation_summary.png"
    fig.savefig(p4, dpi=180, bbox_inches="tight")
    plt.close(fig)
    paths.append(p4)

    return paths

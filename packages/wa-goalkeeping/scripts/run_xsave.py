"""Train, validate, and render Waltzing Analytics Fog visuals for the upgraded xSave model."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.ndimage import gaussian_filter

from wa_goalkeeping.fog_style import (
    CANVAS,
    CARD,
    CORAL,
    FOG_DIV_CMAP,
    FOG_SEQ_CMAP,
    GOLD,
    HAIR,
    INK,
    MUTED,
    MUTED2,
    SAGE,
    STEEL,
    apply_fog_rc,
    draw_fog_chrome,
)
from wa_goalkeeping.opta_parser import parse_all_matches
from wa_goalkeeping.xsave_model import (
    XSaveReport,
    build_gk_perspective_table,
    extract_xsave_dataset,
    train_elite_xsave,
)

RAW_OPTA_DIR = Path("/Users/marclamberts/Event data/Eredivisie")
OUT_DIR = Path(__file__).resolve().parent / "output" / "xsave"
DL_DIR = Path("/Users/marclamberts/Downloads/Eredivisie_GK_Models/xsave")
SOURCE_LINE = "Source: Opta Scoresway Event Data · Eredivisie 2026-27 (n=1,371 on-target shots) · xSave Calibrated Ensemble."


def _clean_ax(ax: plt.Axes) -> None:
    ax.set_facecolor(CARD)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(HAIR)
    ax.tick_params(colors=MUTED, labelsize=8.5, length=3)


def plot_01_goalmouth_and_calibration(df: pd.DataFrame, report: XSaveReport, out_dir: Path) -> None:
    fig = plt.figure(figsize=(13.33, 7.5), dpi=180)
    fig.patch.set_facecolor(CANVAS)

    em = report.ensemble_metrics
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · XSAVE MODEL",
        title="Post-Shot xSave — Goal-Mouth Atlas & Calibration",
        subtitle=(
            f"Goalkeeper's view of goal (meters) · OOF ROC-AUC {em['roc_auc']:.3f} · "
            f"Log-Loss {em['log_loss']:.4f} (+{em['skill_pct']:.1f}% vs base) · ECE {em['ece']:.3f}"
        ),
        source=SOURCE_LINE,
    )

    # Left panel: Smooth interpolated xSave surface + contour lines + actual shots
    ax1 = fig.add_axes([0.06, 0.14, 0.48, 0.65])
    _clean_ax(ax1)
    in_box = df[(df["gm_y_gk_m"].between(-3.7, 3.7)) & (df["gm_z_gk_m"].between(0.0, 2.5))].copy()

    # Smooth 2D binned xSave surface (avoids noisy single-shot contour wiggles)
    nx_b, nz_b = 24, 16
    x_edges = np.linspace(-3.66, 3.66, nx_b + 1)
    z_edges = np.linspace(0.0, 2.44, nz_b + 1)
    sum_w, _, _ = np.histogram2d(in_box["gm_y_gk_m"], in_box["gm_z_gk_m"], bins=[x_edges, z_edges], weights=in_box["xSave"])
    cnt_w, _, _ = np.histogram2d(in_box["gm_y_gk_m"], in_box["gm_z_gk_m"], bins=[x_edges, z_edges])
    prior = float(in_box["xSave"].mean())
    smoothed_sum = gaussian_filter(sum_w.T, sigma=1.6, mode="nearest")
    smoothed_cnt = gaussian_filter(cnt_w.T, sigma=1.6, mode="nearest")
    Z_interp = (smoothed_sum + 1.5 * prior) / (smoothed_cnt + 1.5)
    GY, GZ = np.meshgrid(0.5 * (x_edges[:-1] + x_edges[1:]), 0.5 * (z_edges[:-1] + z_edges[1:]))

    im = ax1.imshow(
        Z_interp,
        extent=[-3.66, 3.66, 0.0, 2.44],
        origin="lower",
        aspect="auto",
        cmap=FOG_SEQ_CMAP,
        vmin=0.25,
        vmax=0.85,
        alpha=0.88,
        interpolation="bilinear",
        zorder=1,
    )
    cs = ax1.contour(GY, GZ, Z_interp, levels=[0.40, 0.55, 0.70], colors=[INK], linewidths=1.0, linestyles="--", zorder=2)
    ax1.clabel(cs, fmt=lambda v: f"{int(v*100)}%", fontsize=8.0, colors=INK)

    # Overlay saves vs goals subtly
    saves = in_box[in_box["is_saved"] == 1]
    goals = in_box[in_box["is_goal"] == 1]
    ax1.scatter(saves["gm_y_gk_m"], saves["gm_z_gk_m"], s=11, color=STEEL, alpha=0.45, edgecolors="none", zorder=3, label="Saved")
    ax1.scatter(goals["gm_y_gk_m"], goals["gm_z_gk_m"], s=13, color=CORAL, alpha=0.55, edgecolors="none", zorder=3, label="Goal")

    # Goal frame
    ax1.plot([-3.66, -3.66, 3.66, 3.66], [0, 2.44, 2.44, 0], color=INK, linewidth=2.6, zorder=4)
    ax1.set_xlim(-4.05, 4.05)
    ax1.set_ylim(-0.08, 2.62)
    ax1.set_xlabel("GK Perspective Horizontal (m)  [-3.66m GK Right  |  +3.66m GK Left]", fontsize=9)
    ax1.set_ylabel("Height Above Ground (m)  [2.44m Crossbar]", fontsize=9)
    ax1.set_title("PREDICTED XSAVE SURFACE (GK VIEW)", fontsize=10, fontweight="bold", color=INK, loc="left", pad=8)
    ax1.legend(loc="upper right", frameon=True, facecolor=CARD, edgecolor=HAIR, fontsize=8)
    cbar = fig.colorbar(im, ax=ax1, fraction=0.04, pad=0.02)
    cbar.set_label("Expected Save Probability (xSave)", fontsize=8.5, color=MUTED)
    cbar.ax.tick_params(labelsize=8, colors=MUTED)

    # Right panel: 10-decile calibration curve with 95% binomial CI
    ax2 = fig.add_axes([0.62, 0.14, 0.33, 0.65])
    _clean_ax(ax2)
    bins = np.quantile(df["xSave"], np.linspace(0, 1, 11))
    bins[0], bins[-1] = 0.0, 1.0
    df_b = df.copy()
    df_b["bin"] = pd.cut(df_b["xSave"], bins=np.unique(bins), include_lowest=True)
    cal = df_b.groupby("bin", observed=True).agg(pred=("xSave", "mean"), obs=("is_saved", "mean"), n=("is_saved", "count"))
    se = np.sqrt(cal["obs"] * (1.0 - cal["obs"]) / cal["n"].clip(lower=1))

    ax2.plot([0, 1], [0, 1], "--", color=MUTED2, linewidth=1.2, label="Perfect Calibration")
    ax2.fill_between(cal["pred"], np.clip(cal["obs"] - 1.96 * se, 0, 1), np.clip(cal["obs"] + 1.96 * se, 0, 1), color=STEEL, alpha=0.14)
    ax2.plot(cal["pred"], cal["obs"], "o-", color=STEEL, linewidth=2.2, markersize=6.5, markeredgecolor=CARD, markeredgewidth=1.0, label="xSave Ensemble (OOF)")
    ax2.set_xlim(0.0, 1.0)
    ax2.set_ylim(0.0, 1.0)
    ax2.set_xlabel("Predicted xSave Probability", fontsize=9)
    ax2.set_ylabel("Observed Save Rate", fontsize=9)
    ax2.set_title("OUT-OF-FOLD CALIBRATION (10 DECILES)", fontsize=10, fontweight="bold", color=INK, loc="left", pad=8)
    ax2.grid(True, linestyle=":", alpha=0.7)
    ax2.legend(loc="upper left", frameon=True, facecolor=CARD, edgecolor=HAIR, fontsize=8.5)

    fig.savefig(out_dir / "01_xsave_goalmouth_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_02_leaderboard_fog(gk_df: pd.DataFrame, out_dir: Path) -> None:
    gk_q = gk_df[gk_df["shots_faced"] >= 20].sort_values("GSAA", ascending=True).reset_index(drop=True)

    fig = plt.figure(figsize=(12.2, 8.2), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · SHOT-STOPPING",
        title="Goals Prevented Above Expected (GSAA)",
        subtitle="Post-Shot xSave Ensemble (out-of-fold) · Min 20 unblocked on-target shots faced · Save% vs xSave%",
        source=SOURCE_LINE,
    )

    ax = fig.add_axes([0.27, 0.11, 0.65, 0.70])
    ax.set_facecolor(CARD)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(HAIR)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=MUTED, labelsize=8.5)

    y_pos = np.arange(len(gk_q))
    colors = [SAGE if v >= 0 else CORAL for v in gk_q["GSAA"]]
    ax.axvline(0, color=INK, linewidth=1.0, zorder=2)
    ax.barh(y_pos, gk_q["GSAA"], height=0.62, color=colors, alpha=0.88, zorder=3)
    ax.grid(axis="x", color=HAIR, linewidth=0.7, zorder=1)

    max_abs = max(abs(gk_q["GSAA"].min()), abs(gk_q["GSAA"].max()))
    ax.set_xlim(-max_abs * 1.72, max_abs * 1.62)
    ax.set_yticks([])

    for i, r in gk_q.iterrows():
        val = r["GSAA"]
        ha = "left" if val >= 0 else "right"
        pad = max_abs * 0.025 if val >= 0 else -max_abs * 0.025
        ax.text(
            val + pad,
            i,
            f"{val:+.2f}  ({r['Save_pct']:.1f}% vs {r['xSave_pct']:.1f}%)",
            va="center",
            ha=ha,
            fontsize=8.2,
            fontweight="bold",
            color=INK,
        )
        # Left labels outside axis
        ax.text(
            -max_abs * 1.78,
            i,
            f"{r['gk_name']} · {int(r['shots_faced'])} SoT",
            va="center",
            ha="right",
            fontsize=8.8,
            fontweight="bold" if val > 2.0 else "normal",
            color=INK,
        )

    ax.set_xlabel("Goals Prevented (PSxG Faced - Goals Conceded)", fontsize=9.5, color=MUTED)
    fig.savefig(out_dir / "02_xsave_gk_leaderboard_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_03_gk_zones_fog(gk_df: pd.DataFrame, out_dir: Path) -> None:
    gk_q = gk_df[gk_df["shots_faced"] >= 20].copy().reset_index(drop=True)
    z_cols = [
        "GSAA",
        "GSAA_GK_Left",
        "GSAA_GK_Center",
        "GSAA_GK_Right",
        "GSAA_Low",
        "GSAA_High",
        "GSAA_NearPost",
        "GSAA_FarPost",
    ]
    z_labels = ["Total", "GK Left", "Center", "GK Right", "Low", "High", "Near Post", "Far Post"]
    mat = gk_q[z_cols].values
    ylabels = [f"{r.gk_name} ({int(r.shots_faced)} SoT)" for _, r in gk_q.iterrows()]

    fig = plt.figure(figsize=(13.33, 8.2), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · GOALKEEPER PERSPECTIVE",
        title="Shot-Stopping Profile by Goal Zone & Direction",
        subtitle="Goals prevented (GSAA) split from the goalkeeper's frame: Left/Center/Right, Low/High, Near/Far Post (Min 20 SoT)",
        source=SOURCE_LINE,
    )

    ax = fig.add_axes([0.21, 0.11, 0.73, 0.70])
    sns.heatmap(
        mat,
        annot=True,
        fmt="+.1f",
        cmap=FOG_DIV_CMAP,
        center=0.0,
        vmin=-5.0,
        vmax=5.0,
        linewidths=1.0,
        linecolor=CANVAS,
        xticklabels=z_labels,
        yticklabels=ylabels,
        annot_kws={"size": 8.5, "color": INK},
        cbar_kws={"label": "Goals Prevented (GSAA)"},
        ax=ax,
    )
    ax.tick_params(axis="x", labelsize=9, colors=INK)
    ax.tick_params(axis="y", labelsize=8.8, colors=INK)
    fig.savefig(out_dir / "03_xsave_gk_zones_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def plot_04_drivers_and_subgroups_fog(report: XSaveReport, out_dir: Path) -> None:
    fig = plt.figure(figsize=(13.33, 7.5), dpi=180)
    fig.patch.set_facecolor(CANVAS)
    draw_fog_chrome(
        fig,
        eyebrow="OPTA · EREDIVISIE 2026-27 · MODEL INTERPRETABILITY",
        title="What Drives Post-Shot xSave? Drivers & Subgroup Audit",
        subtitle="Out-of-fold permutation log-loss importance (left) & subgroup calibration across shot contexts (right)",
        source=SOURCE_LINE,
    )

    # Left: Top 15 Permutation Importance
    ax1 = fig.add_axes([0.19, 0.13, 0.27, 0.67])
    _clean_ax(ax1)
    fi = pd.DataFrame(report.feature_importance).head(15).iloc[::-1].reset_index(drop=True)

    def _feat_color(f: str) -> str:
        if f.startswith(("gm_", "dist_nearest", "dist_crossbar", "dist_top", "dist_bot", "corner_", "low_corner", "high_corner", "cross_goal")):
            return CORAL
        if f.startswith(("prev_", "lateral_", "gk_shuffle", "time_since", "poss_", "box_traffic")):
            return SAGE
        return STEEL

    bar_cols = [_feat_color(f) for f in fi["feature"]]
    y1 = np.arange(len(fi))
    ax1.barh(y1, fi["log_loss_importance"], height=0.62, color=bar_cols, alpha=0.88)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(fi["feature"], fontsize=8.3, color=INK)
    ax1.set_xlabel("OOF Log-Loss Increase When Permuted", fontsize=8.8, color=MUTED)
    ax1.set_title("TOP 15 FEATURE DRIVERS", fontsize=10, fontweight="bold", color=INK, loc="left", pad=8)
    ax1.grid(axis="x", linestyle=":", alpha=0.7)

    # Legend for feature groups
    from matplotlib.patches import Patch
    legend_elems = [
        Patch(facecolor=CORAL, label="Goal-Mouth Placement"),
        Patch(facecolor=STEEL, label="Shot Geometry / Qualifiers"),
        Patch(facecolor=SAGE, label="Pre-Shot Shuffle / Sequence"),
    ]
    ax1.legend(handles=legend_elems, loc="lower right", frameon=True, facecolor=CARD, edgecolor=HAIR, fontsize=7.5)

    # Right: Subgroup Calibration Dumbbell (Actual vs xSave)
    ax2 = fig.add_axes([0.67, 0.13, 0.28, 0.67])
    _clean_ax(ax2)
    sub = pd.DataFrame(report.subgroup_metrics).iloc[::-1].reset_index(drop=True)
    y2 = np.arange(len(sub))
    for i, r in sub.iterrows():
        ax2.plot([r["actual_save_rate"] * 100, r["mean_xSave"] * 100], [i, i], color=HAIR, linewidth=2.2, zorder=2)
    ax2.scatter(sub["actual_save_rate"] * 100, y2, s=55, color=INK, zorder=3, label="Actual Save %")
    ax2.scatter(sub["mean_xSave"] * 100, y2, s=55, color=CORAL, marker="D", zorder=4, label="Predicted xSave %")
    ax2.set_yticks(y2)
    ax2.set_yticklabels([f"{r['subgroup']} (n={r['n']})" for _, r in sub.iterrows()], fontsize=8.2, color=INK)
    ax2.set_xlabel("Save Rate (%)", fontsize=8.8, color=MUTED)
    ax2.set_title("SUBGROUP CALIBRATION AUDIT", fontsize=10, fontweight="bold", color=INK, loc="left", pad=8)
    ax2.grid(axis="x", linestyle=":", alpha=0.7)
    ax2.legend(loc="lower right", frameon=True, facecolor=CARD, edgecolor=HAIR, fontsize=8)

    fig.savefig(out_dir / "04_xsave_feature_drivers_fog.png", dpi=180, facecolor=CANVAS)
    plt.close(fig)


def main() -> None:
    apply_fog_rc()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = extract_xsave_dataset(RAW_OPTA_DIR)
    scored_df, report = train_elite_xsave(df, artifact_dir=OUT_DIR)
    parsed = parse_all_matches(RAW_OPTA_DIR)
    gk_persp = build_gk_perspective_table(scored_df, parsed.gk_summary)

    print(f"Dataset: {report.n_samples} shots | Save rate: {report.save_rate:.4f} | Base LogLoss: {report.baseline_log_loss:.4f}")
    print("\n=== OOF Model Comparison (44 Numeric + 2 Categorical Features) ===")
    for name, m in report.models.items():
        print(f"  {name:14s} | LogLoss={m['log_loss']:.4f} | Brier={m['brier']:.4f} | AUC={m['roc_auc']:.4f} | ECE={m['ece']:.4f}")
    em = report.ensemble_metrics
    print("\n=== Nested OOF Calibrated Ensemble ===")
    print("  Weights:", report.ensemble_weights)
    print(f"  Ensemble       | LogLoss={em['log_loss']:.4f} | Brier={em['brier']:.4f} | AUC={em['roc_auc']:.4f} | ECE={em['ece']:.4f} | Skill=+{em['skill_pct']:.2f}%")

    print("\n=== Top 12 Features by OOF Permutation Importance ===")
    print(pd.DataFrame(report.feature_importance).head(12).to_string(index=False))

    scored_df.to_csv(OUT_DIR / "shots_xsave_elite.csv", index=False)
    gk_persp.to_csv(OUT_DIR / "gk_xsave_perspective.csv", index=False)
    (OUT_DIR / "xsave_report.json").write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

    plot_01_goalmouth_and_calibration(scored_df, report, OUT_DIR)
    plot_02_leaderboard_fog(gk_persp, OUT_DIR)
    plot_03_gk_zones_fog(gk_persp, OUT_DIR)
    plot_04_drivers_and_subgroups_fog(report, OUT_DIR)

    # Copy all updated files to Downloads
    DL_DIR.mkdir(parents=True, exist_ok=True)
    for f in OUT_DIR.iterdir():
        if f.is_file():
            (DL_DIR / f.name).write_bytes(f.read_bytes())
    print(f"\nSaved all Fog visuals & data to {OUT_DIR} and {DL_DIR}")


if __name__ == "__main__":
    main()

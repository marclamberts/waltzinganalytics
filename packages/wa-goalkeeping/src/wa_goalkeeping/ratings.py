"""Aggregate out-of-fold expected model predictions into GK metrics, indexes, scores & ratings."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _eb_shrink(raw_diff: pd.Series, exposure: pd.Series, prior_strength: float) -> pd.Series:
    """Empirical Bayes shrinkage of a per-exposure rate toward 0 (league expectation)."""
    denom = exposure + prior_strength
    return np.where(denom > 0, raw_diff / denom, 0.0)


def _zscore_to_rating(series: pd.Series, min_r: float = 35.0, max_r: float = 99.0) -> pd.Series:
    """Map a z-score-like index to a 0-100 rating centered at 68 with std 11."""
    std = float(series.std(ddof=0))
    if std < 1e-9:
        return pd.Series(68.0, index=series.index)
    z = (series - float(series.mean())) / std
    return np.clip(68.0 + 11.0 * z, min_r, max_r).round(1)


def _assign_archetype(row: pd.Series) -> str:
    pillars = {
        "Shot-Stopper": row["Rating_ShotStopping"],
        "Rebound Controller": row["Rating_ReboundControl"],
        "1v1 Specialist": row["Rating_1v1"],
        "Sweeper-Keeper": row["Rating_Sweeping"],
        "Aerial Commander": row["Rating_Claiming"],
    }
    top1 = max(pillars, key=pillars.get)
    sorted_vals = sorted(pillars.values(), reverse=True)
    if sorted_vals[0] >= 75 and sorted_vals[3] >= 68:
        return "Complete Modern GK"
    if sorted_vals[0] < 65:
        return "Developing / Depth GK"
    top2 = sorted(pillars.items(), key=lambda kv: kv[1], reverse=True)[:2]
    if top2[0][0] == "Sweeper-Keeper" and top2[1][0] == "Shot-Stopper":
        return "Sweeper-Shot-Stopper"
    if top2[0][0] == "Aerial Commander" and top2[1][0] == "Rebound Controller":
        return "Box-Commanding GK"
    return top1


def build_gk_ratings(
    gk_summary: pd.DataFrame,
    shots: pd.DataFrame,
    saves: pd.DataFrame,
    oneonones: pd.DataFrame,
    sweep_opps: pd.DataFrame,
    crosses: pd.DataFrame,
    min_minutes_qualified: float = 270.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (all_gks_df, qualified_gks_df) with all metrics, indexes, scores & ratings."""
    # Base GK minutes & distribution
    base = (
        gk_summary.groupby(["gk_id", "gk_name"], as_index=False)
        .agg(
            matches=("match_id", "nunique"),
            minutes=("minutes", "sum"),
            goals_conceded_all=("goals_conceded", "sum"),
            passes_attempted=("passes_attempted", "sum"),
            passes_completed=("passes_completed", "sum"),
            long_passes_attempted=("long_passes_attempted", "sum"),
            long_passes_completed=("long_passes_completed", "sum"),
            recoveries=("recoveries", "sum"),
            clearances=("clearances", "sum"),
            oob_def_actions=("oob_def_actions", "sum"),
        )
    )
    base["n90"] = (base["minutes"] / 90.0).clip(lower=0.1)
    base["pass_pct"] = np.where(base["passes_attempted"] > 0, base["passes_completed"] / base["passes_attempted"], 0.0)
    base["long_pass_pct"] = np.where(
        base["long_passes_attempted"] > 0, base["long_passes_completed"] / base["long_passes_attempted"], 0.0
    )

    # 1. Shot-Stopping (xSave)
    g_shots = (
        shots.groupby("gk_id", as_index=False)
        .agg(
            shots_on_target_faced=("is_saved", "count"),
            saves_on_target=("is_saved", "sum"),
            goals_conceded_shots=("is_goal", "sum"),
            xSave_sum=("xSave", "sum"),
            PSxG_faced=("PSxG", "sum"),
        )
    )
    g_shots["GSAA"] = g_shots["PSxG_faced"] - g_shots["goals_conceded_shots"]  # == saves - xSave_sum
    g_shots["save_pct"] = np.where(
        g_shots["shots_on_target_faced"] > 0, g_shots["saves_on_target"] / g_shots["shots_on_target_faced"], 0.0
    )
    g_shots["xSave_pct"] = np.where(
        g_shots["shots_on_target_faced"] > 0, g_shots["xSave_sum"] / g_shots["shots_on_target_faced"], 0.0
    )

    # 2. Rebound Control (xRebound)
    g_saves = (
        saves.groupby("gk_id", as_index=False)
        .agg(
            gk_saves_total=("is_rebound_any", "count"),
            clean_catches=("is_caught_or_collected", "sum"),
            rebounds_any=("is_rebound_any", "sum"),
            xRebound_Any_sum=("xRebound_Any", "sum"),
            danger_rebounds=("is_danger_rebound", "sum"),
            xRebound_Danger_sum=("xRebound_Danger", "sum"),
        )
    )
    # Positive = fewer dangerous rebounds / fewer parries than expected
    g_saves["Danger_Rebounds_Prevented"] = g_saves["xRebound_Danger_sum"] - g_saves["danger_rebounds"]
    g_saves["Clean_Catches_Above_Exp"] = g_saves["xRebound_Any_sum"] - g_saves["rebounds_any"]

    # 3. 1-on-1 Duels (x1v1)
    g_1v1 = (
        oneonones.groupby("gk_id", as_index=False)
        .agg(
            duels_1v1=("gk_won", "count"),
            duels_1v1_won=("gk_won", "sum"),
            x1v1_win_sum=("x1v1_win", "sum"),
            smothers=("event_kind", lambda s: int((s == "smother").sum())),
        )
    )
    g_1v1["OneOnOne_Won_Above_Exp"] = g_1v1["duels_1v1_won"] - g_1v1["x1v1_win_sum"]

    # 4. Sweeping (xSweep)
    g_sweep = (
        sweep_opps.groupby("gk_id", as_index=False)
        .agg(
            sweep_opps_faced=("swept", "count"),
            sweeps_attempted=("swept", "sum"),
            xSweep_Attempt_sum=("xSweep_Attempt", "sum"),
            sweeps_successful=("sweep_success", "sum"),
            xSweep_Success_sum=("xSweep_Success", "sum"),
        )
    )
    g_sweep["Sweeps_Above_Exp"] = g_sweep["sweeps_attempted"] - g_sweep["xSweep_Attempt_sum"]
    g_sweep["Sweep_Success_Above_Exp"] = g_sweep["sweeps_successful"] - g_sweep["xSweep_Success_sum"].fillna(0.0)

    # 5. Aerial Claiming (xClaim)
    g_claim = (
        crosses.groupby("gk_id", as_index=False)
        .agg(
            box_crosses_faced=("gk_intervened", "count"),
            cross_interventions=("gk_intervened", "sum"),
            xClaim_Attempt_sum=("xClaim_Attempt", "sum"),
            clean_claims=("claimed_clean", "sum"),
            xClaim_Clean_sum=("xClaim_Clean", "sum"),
            punches=("punched", "sum"),
        )
    )
    g_claim["Claim_Interventions_Above_Exp"] = g_claim["cross_interventions"] - g_claim["xClaim_Attempt_sum"]
    g_claim["Clean_Claims_Above_Exp"] = g_claim["clean_claims"] - g_claim["xClaim_Clean_sum"]

    # Merge all tables
    df = base.copy()
    for part in (g_shots, g_saves, g_1v1, g_sweep, g_claim):
        df = df.merge(part, on="gk_id", how="left")

    fill_zero_cols = [c for c in df.columns if c not in ("gk_id", "gk_name")]
    df[fill_zero_cols] = df[fill_zero_cols].fillna(0.0)

    # Per-90 metrics
    df["GSAA_p90"] = df["GSAA"] / df["n90"]
    df["PSxG_faced_p90"] = df["PSxG_faced"] / df["n90"]
    df["Danger_Reb_Prev_p90"] = df["Danger_Rebounds_Prevented"] / df["n90"]
    df["OneOnOne_AAE_p90"] = df["OneOnOne_Won_Above_Exp"] / df["n90"]
    df["Sweeps_Above_Exp_p90"] = df["Sweeps_Above_Exp"] / df["n90"]
    df["Clean_Claims_Above_Exp_p90"] = df["Clean_Claims_Above_Exp"] / df["n90"]
    df["OOB_Actions_p90"] = df["oob_def_actions"] / df["n90"]

    # Empirical Bayes Shrunk Pillar Indexes (computed across qualified GKs for z-scaling, applied to all)
    df["Index_ShotStopping"] = _eb_shrink(df["GSAA"], df["shots_on_target_faced"], prior_strength=25.0) * 10.0
    df["Index_ReboundControl"] = (
        _eb_shrink(df["Danger_Rebounds_Prevented"], df["gk_saves_total"], prior_strength=20.0) * 7.0
        + _eb_shrink(df["Clean_Catches_Above_Exp"], df["gk_saves_total"], prior_strength=20.0) * 3.0
    )
    df["Index_1v1"] = _eb_shrink(df["OneOnOne_Won_Above_Exp"], df["duels_1v1"], prior_strength=6.0) * 10.0
    df["Index_Sweeping"] = (
        _eb_shrink(df["Sweeps_Above_Exp"], df["n90"], prior_strength=4.0) * 0.7
        + _eb_shrink(df["Sweep_Success_Above_Exp"], df["sweeps_attempted"], prior_strength=5.0) * 3.0
    )
    df["Index_Claiming"] = (
        _eb_shrink(df["Clean_Claims_Above_Exp"], df["n90"], prior_strength=4.0) * 0.65
        + _eb_shrink(df["Claim_Interventions_Above_Exp"], df["n90"], prior_strength=4.0) * 0.35
    )

    # Calibrate 0-100 Ratings using the qualified GK pool (min_minutes_qualified) so backups don't distort std
    qual_mask = df["minutes"] >= min_minutes_qualified
    if qual_mask.sum() < 5:
        qual_mask = df["minutes"] > 0

    pillar_pairs = [
        ("Index_ShotStopping", "Rating_ShotStopping"),
        ("Index_ReboundControl", "Rating_ReboundControl"),
        ("Index_1v1", "Rating_1v1"),
        ("Index_Sweeping", "Rating_Sweeping"),
        ("Index_Claiming", "Rating_Claiming"),
    ]
    for idx_col, rat_col in pillar_pairs:
        mu = float(df.loc[qual_mask, idx_col].mean())
        sd = max(float(df.loc[qual_mask, idx_col].std(ddof=0)), 1e-6)
        df[rat_col] = np.clip(68.0 + 11.0 * ((df[idx_col] - mu) / sd), 35.0, 99.0).round(1)

    # Composite Goalkeeper Index (GKI): weighted combination of standardized pillar indexes
    # Weights reflect match-impact: Shot-Stopping (35%), Rebound Control (18%), 1v1 (17%), Sweeping (15%), Claiming (15%)
    weights = {
        "Rating_ShotStopping": 0.35,
        "Rating_ReboundControl": 0.18,
        "Rating_1v1": 0.17,
        "Rating_Sweeping": 0.15,
        "Rating_Claiming": 0.15,
    }
    raw_gki = sum(w * (df[col] - 68.0) / 11.0 for col, w in weights.items())
    df["GKI_Score"] = raw_gki.round(3)
    mu_g = float(df.loc[qual_mask, "GKI_Score"].mean())
    sd_g = max(float(df.loc[qual_mask, "GKI_Score"].std(ddof=0)), 1e-6)
    df["Overall_GK_Rating"] = np.clip(68.0 + 11.0 * ((df["GKI_Score"] - mu_g) / sd_g), 40.0, 99.0).round(1)

    df["Archetype"] = df.apply(_assign_archetype, axis=1)
    df = df.sort_values(["Overall_GK_Rating", "minutes"], ascending=[False, False]).reset_index(drop=True)
    df["Rank_All"] = np.arange(1, len(df) + 1)

    qual_df = df[df["minutes"] >= min_minutes_qualified].copy().reset_index(drop=True)
    qual_df["Rank_Qualified"] = np.arange(1, len(qual_df) + 1)
    return df, qual_df

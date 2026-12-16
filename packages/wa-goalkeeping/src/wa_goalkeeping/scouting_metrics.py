"""Comprehensive 9-pillar Goalkeeper Scouting Metrics, Indexes, Scores & Ratings."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .opta_parser import PITCH_LENGTH_M, _abs_sec, _parse_lineups_and_gks, _qmap, _to_float


def _eb_shrink(raw_diff: pd.Series, exposure: pd.Series, prior_strength: float) -> pd.Series:
    denom = exposure + prior_strength
    return np.where(denom > 0, raw_diff / denom, 0.0)


def _calibrate_0_100(series: pd.Series, qual_mask: pd.Series, min_r: float = 35.0, max_r: float = 99.0) -> pd.Series:
    mu = float(series[qual_mask].mean()) if qual_mask.any() else float(series.mean())
    sd = float(series[qual_mask].std(ddof=0)) if qual_mask.any() else float(series.std(ddof=0))
    sd = max(sd, 1e-6)
    return np.clip(68.0 + 11.0 * ((series - mu) / sd), min_r, max_r).round(1)


def extract_detailed_gk_opta_metrics(data_dir: str | Path) -> pd.DataFrame:
    """Extract granular Passing, Distribution, Build-Up, Leaving-Line, Ball-Handling,
    Clean Sheets & Penalty metrics directly from raw Opta JSONs.
    """
    files = sorted(Path(data_dir).glob("*.json"))
    gk_rows: dict[tuple[str, str], dict[str, Any]] = {}
    gk_names: dict[str, str] = {}

    for fpath in files:
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        events: list[dict[str, Any]] = raw.get("event", [])
        if not events:
            continue

        gk_timeline, player_names, gk_ids, max_min = _parse_lineups_and_gks(events)
        teams = list(gk_timeline.keys())
        if len(teams) != 2:
            continue
        for e in events:
            pid, pname = e.get("playerId"), e.get("playerName")
            if pid and pname:
                player_names[pid] = pname
        for pid in gk_ids:
            if pid in player_names:
                gk_names[pid] = player_names[pid]

        # Track goals conceded per team in match for Clean Sheets
        team_ga = {teams[0]: 0, teams[1]: 0}
        for e in events:
            if e.get("typeId") == 16:
                qm = _qmap(e)
                tid = str(e.get("contestantId"))
                if tid in team_ga:
                    other = teams[1] if tid == teams[0] else teams[0]
                    if 28 in qm:
                        team_ga[tid] += 1
                    else:
                        team_ga[other] += 1

        total_sec = max(90.0 * 60.0, max_min * 60.0)
        match_gks: dict[tuple[str, str], dict[str, Any]] = {}
        for tid, tl in gk_timeline.items():
            for i, (s_sec, pid, _) in enumerate(tl):
                e_sec = tl[i + 1][0] if i + 1 < len(tl) else total_sec
                mins = max(0.0, (e_sec - s_sec) / 60.0)
                k = (pid, tid)
                if k not in match_gks:
                    match_gks[k] = {
                        "gk_id": pid,
                        "minutes": 0.0,
                        "clean_sheet": int(team_ga.get(tid, 1) == 0 and mins >= 60.0),
                        "penalties_faced": 0,
                        "penalties_saved": 0,
                        # Passing & Distribution
                        "passes_att": 0,
                        "passes_cmp": 0,
                        "short_passes_att": 0,
                        "short_passes_cmp": 0,
                        "med_passes_att": 0,
                        "med_passes_cmp": 0,
                        "long_passes_att": 0,
                        "long_passes_cmp": 0,
                        "prog_passes": 0,
                        "opp_half_passes": 0,
                        "final_third_passes": 0,
                        "goal_kicks_att": 0,
                        "goal_kicks_cmp": 0,
                        "goal_kick_len_sum": 0.0,
                        "throws_att": 0,
                        "throws_cmp": 0,
                        "launches_35m": 0,
                        "dist_left": 0,
                        "dist_center": 0,
                        "dist_right": 0,
                        # Build-Up
                        "gk_touches": 0,
                        "gk_carries": 0,
                        # Leaving Line
                        "def_action_x_sum": 0.0,
                        "def_action_cnt": 0,
                        "actions_outside_6yd": 0,
                        "actions_outside_18yd": 0,
                        "actions_beyond_6m": 0,
                        # Ball Handling
                        "keeper_pickups_52": 0,
                        "gk_errors_51": 0,
                        "quick_releases_4s": 0,
                        "release_opportunities": 0,
                    }
                match_gks[k]["minutes"] += mins

        last_catch_sec: dict[tuple[str, str], float] = {}
        for e in events:
            pid = e.get("playerId")
            tid = str(e.get("contestantId"))
            if (pid, tid) not in match_gks:
                continue
            st = match_gks[(pid, tid)]
            ev_t = e.get("typeId")
            qm = _qmap(e)
            ok = int(e.get("outcome", 0) == 1)
            ex = float(e.get("x", 5.0))
            ey = float(e.get("y", 50.0))
            t_sec = _abs_sec(e)

            if ev_t in (10, 11, 52):
                last_catch_sec[(pid, tid)] = t_sec
                st["release_opportunities"] += 1

            if ev_t in (1, 3, 7, 8, 10, 11, 12, 41, 49, 52, 54, 59, 61):
                st["gk_touches"] += 1

            # Passes (typeId 1)
            if ev_t == 1:
                if (pid, tid) in last_catch_sec and (t_sec - last_catch_sec[(pid, tid)]) <= 4.5:
                    st["quick_releases_4s"] += 1
                    last_catch_sec.pop((pid, tid), None)
                st["passes_att"] += 1
                st["passes_cmp"] += ok
                ex_end = _to_float(qm.get(140), ex)
                ey_end = _to_float(qm.get(141), ey)
                plen = _to_float(
                    qm.get(212),
                    math.hypot((ex_end - ex) * 1.05, (ey_end - ey) * 0.68),
                )
                if plen < 18.0:
                    st["short_passes_att"] += 1
                    st["short_passes_cmp"] += ok
                elif plen < 32.0:
                    st["med_passes_att"] += 1
                    st["med_passes_cmp"] += ok
                else:
                    st["long_passes_att"] += 1
                    st["long_passes_cmp"] += ok
                if plen >= 35.0:
                    st["launches_35m"] += 1
                if (ex_end - ex) >= 12.0 and ok == 1:
                    st["prog_passes"] += 1
                if ex_end >= 50.0:
                    st["opp_half_passes"] += 1
                if ex_end >= 66.7:
                    st["final_third_passes"] += 1

                if 124 in qm:  # Goal kick
                    st["goal_kicks_att"] += 1
                    st["goal_kicks_cmp"] += ok
                    st["goal_kick_len_sum"] += plen
                if 123 in qm:  # Keeper throw
                    st["throws_att"] += 1
                    st["throws_cmp"] += ok

                if ey_end > 66.0:
                    st["dist_left"] += 1
                elif ey_end < 34.0:
                    st["dist_right"] += 1
                else:
                    st["dist_center"] += 1

            # Carries / Take-ons (3, 61)
            if ev_t in (3, 61):
                st["gk_carries"] += 1

            # Leaving Line / Defensive Positioning
            if ev_t in (7, 8, 10, 11, 12, 41, 49, 52, 54, 59):
                x_m = ex / 100.0 * PITCH_LENGTH_M
                st["def_action_x_sum"] += x_m
                st["def_action_cnt"] += 1
                if x_m > 5.5 or ey < 36.8 or ey > 63.2:
                    st["actions_outside_6yd"] += 1
                if x_m > 16.5 or ey < 21.1 or ey > 78.9:
                    st["actions_outside_18yd"] += 1
                if x_m > 6.0:
                    st["actions_beyond_6m"] += 1

            # Ball Handling
            if ev_t == 52:
                st["keeper_pickups_52"] += 1
            if ev_t == 51:
                st["gk_errors_51"] += 1

            # Penalties faced
            if ev_t == 58:
                st["penalties_faced"] += 1
                if 187 in qm:
                    st["penalties_saved"] += 1

        for (pid, tid), st in match_gks.items():
            if pid not in gk_rows:
                gk_rows[pid] = {k: v for k, v in st.items()}
                gk_rows[pid]["matches"] = 0
                gk_rows[pid]["clean_sheets"] = 0
                gk_rows[pid].pop("clean_sheet", None)
            else:
                for k, v in st.items():
                    if k not in ("gk_id", "clean_sheet"):
                        gk_rows[pid][k] += v
            gk_rows[pid]["matches"] += 1
            gk_rows[pid]["clean_sheets"] += st["clean_sheet"]

    df = pd.DataFrame(list(gk_rows.values()))
    df["gk_name"] = df["gk_id"].map(gk_names).fillna(df["gk_id"])
    df["n90"] = (df["minutes"] / 90.0).clip(lower=0.1)

    # Derived Rates
    df["pass_pct"] = np.where(df["passes_att"] > 0, df["passes_cmp"] / df["passes_att"] * 100.0, 0.0)
    df["short_pass_pct"] = np.where(df["short_passes_att"] > 0, df["short_passes_cmp"] / df["short_passes_att"] * 100.0, 0.0)
    df["med_pass_pct"] = np.where(df["med_passes_att"] > 0, df["med_passes_cmp"] / df["med_passes_att"] * 100.0, 0.0)
    df["long_pass_pct"] = np.where(df["long_passes_att"] > 0, df["long_passes_cmp"] / df["long_passes_att"] * 100.0, 0.0)
    df["short_pass_share_pct"] = np.where(df["passes_att"] > 0, df["short_passes_att"] / df["passes_att"] * 100.0, 0.0)
    df["launch_pct"] = np.where(df["passes_att"] > 0, df["launches_35m"] / df["passes_att"] * 100.0, 0.0)
    df["goal_kicks_cmp_pct"] = np.where(df["goal_kicks_att"] > 0, df["goal_kicks_cmp"] / df["goal_kicks_att"] * 100.0, 0.0)
    df["goal_kick_avg_len_m"] = np.where(df["goal_kicks_att"] > 0, df["goal_kick_len_sum"] / df["goal_kicks_att"], 0.0)
    df["throws_cmp_pct"] = np.where(df["throws_att"] > 0, df["throws_cmp"] / df["throws_att"] * 100.0, 0.0)
    df["buildup_passes_p90"] = (df["short_passes_att"] + df["med_passes_att"]) / df["n90"]
    df["buildup_retention_pct"] = np.where(
        (df["short_passes_att"] + df["med_passes_att"]) > 0,
        (df["short_passes_cmp"] + df["med_passes_cmp"]) / (df["short_passes_att"] + df["med_passes_att"]) * 100.0,
        0.0,
    )
    df["touches_p90"] = df["gk_touches"] / df["n90"]
    df["prog_passes_p90"] = df["prog_passes"] / df["n90"]
    df["gk_carries_p90"] = df["gk_carries"] / df["n90"]
    df["avg_gk_action_x_m"] = np.where(df["def_action_cnt"] > 0, df["def_action_x_sum"] / df["def_action_cnt"], 0.0)
    df["actions_outside_6yd_p90"] = df["actions_outside_6yd"] / df["n90"]
    df["actions_outside_18yd_p90"] = df["actions_outside_18yd"] / df["n90"]
    df["line_aggression_pct"] = np.where(df["def_action_cnt"] > 0, df["actions_beyond_6m"] / df["def_action_cnt"] * 100.0, 0.0)
    df["quick_release_pct"] = np.where(df["release_opportunities"] > 0, df["quick_releases_4s"] / df["release_opportunities"] * 100.0, 0.0)
    tot_dist = (df["dist_left"] + df["dist_center"] + df["dist_right"]).clip(lower=1)
    df["dist_left_pct"] = df["dist_left"] / tot_dist * 100.0
    df["dist_center_pct"] = df["dist_center"] / tot_dist * 100.0
    df["dist_right_pct"] = df["dist_right"] / tot_dist * 100.0
    return df


def build_master_scouting_table(
    opta_detail: pd.DataFrame,
    gk_xsave: pd.DataFrame,
    saves_df: pd.DataFrame,
    oneonones_df: pd.DataFrame,
    sweeps_df: pd.DataFrame,
    crosses_df: pd.DataFrame,
    xdanger_df: pd.DataFrame,
    tm_matched_df: pd.DataFrame,
    min_minutes_qualified: float = 270.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Combine all 9 pillars, xDanger 3.1, 5 expected models, and Transfermarkt into
    master scouting tables (all_gks, qualified_gks).
    """
    df = opta_detail.copy()

    # Merge xSave GK-perspective table
    xsave_cols = [
        "gk_id", "shots_faced", "saves", "goals_conceded", "xSave_sum", "PSxG_faced",
        "GSAA", "PSxG_per_shot", "Save_pct", "xSave_pct", "Save_pct_above_exp",
        "GSAA_p90", "GSAA_per_100_SoT", "GSAA_GK_Left", "GSAA_GK_Center", "GSAA_GK_Right",
        "GSAA_Low", "GSAA_High", "GSAA_NearPost", "GSAA_FarPost",
    ]
    df = df.merge(gk_xsave[xsave_cols], on="gk_id", how="left")

    # Rebounds & Ball Handling from saves_df
    g_sav = (
        saves_df.groupby("gk_id", as_index=False)
        .agg(
            gk_saves_total=("is_rebound_any", "count"),
            clean_catches_176=("is_caught_or_collected", "sum"),
            parried_safe_173=("is_parried_safe", "sum"),
            parried_danger_174=("is_parried_danger", "sum"),
            opp_shot_within_5s=("opp_shot_within_5s", "sum"),
            rebounds_any=("is_rebound_any", "sum"),
            xRebound_Any_sum=("xRebound_Any", "sum"),
            danger_rebounds=("is_danger_rebound", "sum"),
            xRebound_Danger_sum=("xRebound_Danger", "sum"),
        )
    )
    g_sav["Danger_Rebounds_Prevented"] = g_sav["xRebound_Danger_sum"] - g_sav["danger_rebounds"]
    g_sav["Clean_Catches_Above_Exp"] = g_sav["xRebound_Any_sum"] - g_sav["rebounds_any"]
    g_sav["clean_catch_rate_pct"] = np.where(g_sav["gk_saves_total"] > 0, g_sav["clean_catches_176"] / g_sav["gk_saves_total"] * 100.0, 0.0)
    df = df.merge(g_sav, on="gk_id", how="left")

    # 1v1 & Smothers
    g_1v1 = (
        oneonones_df.groupby("gk_id", as_index=False)
        .agg(
            duels_1v1=("gk_won", "count"),
            duels_1v1_won=("gk_won", "sum"),
            x1v1_win_sum=("x1v1_win", "sum"),
            smothers=("event_kind", lambda s: int((s == "smother").sum())),
        )
    )
    g_1v1["OneOnOne_Won_Above_Exp"] = g_1v1["duels_1v1_won"] - g_1v1["x1v1_win_sum"]
    df = df.merge(g_1v1, on="gk_id", how="left")

    # Sweeping
    g_swp = (
        sweeps_df.groupby("gk_id", as_index=False)
        .agg(
            sweep_opps_faced=("swept", "count"),
            sweeps_attempted=("swept", "sum"),
            xSweep_Attempt_sum=("xSweep_Attempt", "sum"),
            sweeps_successful=("sweep_success", "sum"),
        )
    )
    g_swp["Sweeps_Above_Exp"] = g_swp["sweeps_attempted"] - g_swp["xSweep_Attempt_sum"]
    g_swp["sweep_success_pct"] = np.where(g_swp["sweeps_attempted"] > 0, g_swp["sweeps_successful"] / g_swp["sweeps_attempted"] * 100.0, 0.0)
    df = df.merge(g_swp, on="gk_id", how="left")

    # Claiming
    g_clm = (
        crosses_df.groupby("gk_id", as_index=False)
        .agg(
            box_crosses_faced=("gk_intervened", "count"),
            cross_interventions=("gk_intervened", "sum"),
            xClaim_Attempt_sum=("xClaim_Attempt", "sum"),
            clean_claims=("claimed_clean", "sum"),
            xClaim_Clean_sum=("xClaim_Clean", "sum"),
            punches=("punched", "sum"),
        )
    )
    g_clm["Clean_Claims_Above_Exp"] = g_clm["clean_claims"] - g_clm["xClaim_Clean_sum"]
    g_clm["Claim_Interventions_Above_Exp"] = g_clm["cross_interventions"] - g_clm["xClaim_Attempt_sum"]
    g_clm["cross_command_pct"] = np.where(g_clm["box_crosses_faced"] > 0, g_clm["clean_claims"] / g_clm["box_crosses_faced"] * 100.0, 0.0)
    df = df.merge(g_clm, on="gk_id", how="left")

    # Merge xDanger 3.1 by gk_name (xDanger uses hashed numeric player_id)
    if "gk_name" in xdanger_df.columns:
        xd_clean = xdanger_df.drop(columns=["gk_id"], errors="ignore").dropna(subset=["gk_name"])
        xd_clean = xd_clean.drop_duplicates(subset=["gk_name"])
        df = df.merge(xd_clean, on="gk_name", how="left")
    else:
        df = df.merge(xdanger_df, on="gk_id", how="left")

    # Merge Transfermarkt
    if not tm_matched_df.empty:
        df = df.merge(tm_matched_df, on="gk_name", how="left")

    num_fill = [c for c in df.columns if df[c].dtype.kind in ("i", "f") and c not in ("tm_age", "tm_height_cm")]
    df[num_fill] = df[num_fill].fillna(0.0)

    df["Sweeps_Above_Exp_p90"] = df["Sweeps_Above_Exp"] / df["n90"]
    df["Clean_Claims_Above_Exp_p90"] = df["Clean_Claims_Above_Exp"] / df["n90"]
    df["ball_security_pct"] = np.where(
        (df["clean_catches_176"] + df["keeper_pickups_52"] + df["clean_claims"] + df["gk_errors_51"]) > 0,
        (df["clean_catches_176"] + df["keeper_pickups_52"] + df["clean_claims"])
        / (df["clean_catches_176"] + df["keeper_pickups_52"] + df["clean_claims"] + df["gk_errors_51"] + df["parried_danger_174"])
        * 100.0,
        0.0,
    )

    # 9 Pillar Raw Indexes
    df["Idx_ShotStopping"] = (
        _eb_shrink(df["GSAA"], df["shots_faced"], 25.0) * 6.0
        + _eb_shrink(df["xd31_GSAA"], df["xd31_sot_faced"], 25.0) * 4.0
    )
    df["Idx_Passing"] = (
        _eb_shrink(df["xd31_pass_over_exp_pct"] * df["xd31_passes"] / 100.0, df["xd31_passes"], 60.0) * 6.0
        + _eb_shrink(df["prog_passes"], df["n90"], 4.0) * 0.4
    )
    df["Idx_Distribution"] = (
        _eb_shrink(df["xd31_xd_added"], df["n90"], 4.0) * 5.0
        + _eb_shrink(df["long_passes_cmp"], df["long_passes_att"], 30.0) * 3.0
    )
    df["Idx_BuildUp"] = (
        _eb_shrink(df["xd31_buildup_xd_added"], df["n90"], 4.0) * 5.0
        + _eb_shrink(df["buildup_passes_p90"] * (df["buildup_retention_pct"] / 100.0), df["n90"], 4.0) * 0.25
    )
    df["Idx_Sweeping"] = _eb_shrink(df["Sweeps_Above_Exp"], df["n90"], 4.0) * 0.8 + _eb_shrink(df["actions_outside_18yd"], df["n90"], 4.0) * 0.2
    df["Idx_LeavingLine"] = (
        _eb_shrink(df["avg_gk_action_x_m"] * df["n90"], df["n90"], 3.0) * 0.4
        + _eb_shrink(df["actions_outside_6yd"], df["n90"], 4.0) * 0.4
        + _eb_shrink(df["smothers"], df["n90"], 4.0) * 1.5
    )
    df["Idx_BallHandling"] = (
        _eb_shrink(df["Clean_Catches_Above_Exp"], df["gk_saves_total"], 20.0) * 5.0
        + _eb_shrink(df["ball_security_pct"] - 70.0, df["n90"], 4.0) * 0.1
    )
    df["Idx_Claiming"] = (
        _eb_shrink(df["Clean_Claims_Above_Exp"], df["n90"], 4.0) * 0.65
        + _eb_shrink(df["Claim_Interventions_Above_Exp"], df["n90"], 4.0) * 0.35
    )
    df["Idx_ReboundSaves"] = _eb_shrink(df["Danger_Rebounds_Prevented"], df["gk_saves_total"], 20.0) * 10.0
    df["Idx_1v1"] = _eb_shrink(df["OneOnOne_Won_Above_Exp"], df["duels_1v1"], 6.0) * 10.0

    qual_mask = df["minutes"] >= min_minutes_qualified
    if qual_mask.sum() < 5:
        qual_mask = df["minutes"] > 0

    rating_map = [
        ("Idx_ShotStopping", "Rating_ShotStopping"),
        ("Idx_Passing", "Rating_Passing"),
        ("Idx_Distribution", "Rating_Distribution"),
        ("Idx_BuildUp", "Rating_BuildUp"),
        ("Idx_Sweeping", "Rating_Sweeping"),
        ("Idx_LeavingLine", "Rating_LeavingLine"),
        ("Idx_BallHandling", "Rating_BallHandling"),
        ("Idx_Claiming", "Rating_Claiming"),
        ("Idx_ReboundSaves", "Rating_ReboundSaves"),
        ("Idx_1v1", "Rating_1v1"),
    ]
    df = df.copy()
    for idx_col, rat_col in rating_map:
        df[rat_col] = _calibrate_0_100(df[idx_col], qual_mask)

    # Composite Indexes
    df["Shot_Stopping_Index"] = (0.70 * df["Rating_ShotStopping"] + 0.30 * df["Rating_1v1"]).round(1)
    df["In_Possession_Index"] = (0.35 * df["Rating_Passing"] + 0.35 * df["Rating_Distribution"] + 0.30 * df["Rating_BuildUp"]).round(1)
    df["Proactive_Box_Index"] = (0.35 * df["Rating_Sweeping"] + 0.30 * df["Rating_LeavingLine"] + 0.35 * df["Rating_Claiming"]).round(1)
    df["Ball_Control_Index"] = (0.50 * df["Rating_BallHandling"] + 0.50 * df["Rating_ReboundSaves"]).round(1)

    df["Overall_GK_Rating"] = (
        0.34 * df["Shot_Stopping_Index"]
        + 0.24 * df["In_Possession_Index"]
        + 0.22 * df["Proactive_Box_Index"]
        + 0.20 * df["Ball_Control_Index"]
    ).round(1)

    # Recruitment Scouting Value Score (rewards high performance + younger age + reasonable market value)
    age_num = pd.to_numeric(df.get("tm_age"), errors="coerce").fillna(27.0)
    mv_m = (pd.to_numeric(df.get("tm_market_value_eur"), errors="coerce").fillna(1_500_000.0) / 1_000_000.0).clip(lower=0.25)
    age_bonus = np.clip((28.0 - age_num) * 0.8, -4.0, 7.0)
    value_eff = np.clip(2.5 - np.log1p(mv_m), -2.0, 3.0)
    df["Scouting_Value_Score"] = np.clip(df["Overall_GK_Rating"] + age_bonus + value_eff, 40.0, 99.0).round(1)

    def _arch(r: pd.Series) -> str:
        if r["Overall_GK_Rating"] >= 74 and r["In_Possession_Index"] >= 70 and r["Proactive_Box_Index"] >= 70:
            return "Complete Modern GK"
        if r["Shot_Stopping_Index"] >= 76 and r["In_Possession_Index"] < 66:
            return "Elite Shot-Stopper"
        if r["In_Possession_Index"] >= 74:
            return "Ball-Playing Keeper"
        if r["Proactive_Box_Index"] >= 74:
            return "Sweeper-Commander"
        if r["Ball_Control_Index"] >= 74:
            return "Handling & Rebound Specialist"
        return "Balanced / Depth GK"

    df["Archetype"] = df.apply(_arch, axis=1)
    df = df.sort_values(["Overall_GK_Rating", "minutes"], ascending=[False, False]).reset_index(drop=True)
    df["Rank_All"] = np.arange(1, len(df) + 1)

    qual = df[qual_mask].copy().sort_values(["Overall_GK_Rating", "minutes"], ascending=[False, False]).reset_index(drop=True)
    qual["Rank_Qualified"] = np.arange(1, len(qual) + 1)
    return df, qual

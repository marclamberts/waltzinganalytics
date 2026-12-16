"""Extract GK shot-stopping (xG, xDanger, PSxG, xGOT, GSAA, Goals Prevented) and
in-possession (xPass, xDanger Added, Net Added, Match Rating) metrics from xDanger 3.1.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

XDANGER_PROJECT_DIR = Path(
    os.environ.get("WA_XDANGER_DIR", "/Users/marclamberts/Downloads/02 Models & Analytics/xDanger 3.1")
)
XDANGER_BIN = os.environ.get("WA_XDANGER_BIN", "xdanger")


def run_xdanger_for_league(comp: str) -> None:
    """Run `xdanger run "<comp>" --provider opta` to refresh gold parquets."""
    res = subprocess.run(
        [XDANGER_BIN, "run", comp, "--provider", "opta"],
        cwd=str(XDANGER_PROJECT_DIR),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if res.returncode != 0:
        raise RuntimeError(f"xdanger run failed ({res.returncode}):\n{(res.stdout + res.stderr)[-1200:]}")


def extract_xdanger_gk_metrics(comp: str, xd_root: Path = XDANGER_PROJECT_DIR) -> pd.DataFrame:
    """Aggregate xDanger 3.1 gold tables to goalkeeper level for `comp`."""
    gold_dir = xd_root / "data" / "gold" / "opta" / comp
    shots_p = gold_dir / "shots.parquet"
    actions_p = gold_dir / "actions.parquet"
    passes_p = gold_dir / "passes.parquet"
    ratings_p = gold_dir / "ratings.parquet"

    if not shots_p.exists():
        raise FileNotFoundError(f"xDanger 3.1 gold shots.parquet not found at {shots_p}")

    # 1. Shots Against GK
    s_cols = ["gk_id", "match_id", "on_target", "goal", "m1", "xdanger", "xgot", "psxg", "gk_saved"]
    shots = pd.read_parquet(shots_p, columns=s_cols)
    shots = shots[shots["gk_id"].notna()].copy()
    shots["gk_id"] = shots["gk_id"].astype(str)

    g_shots = (
        shots.groupby("gk_id", as_index=False)
        .agg(
            xd31_matches=("match_id", "nunique"),
            xd31_shots_faced=("goal", "count"),
            xd31_sot_faced=("on_target", "sum"),
            xd31_saves=("gk_saved", "sum"),
            xd31_goals_against=("goal", "sum"),
            xd31_xG_against=("m1", "sum"),
            xd31_xDanger_against=("xdanger", "sum"),
            xd31_xGOT_against=("xgot", "sum"),
            xd31_PSxG_against=("psxg", "sum"),
        )
    )
    g_shots["xd31_GSAA"] = g_shots["xd31_PSxG_against"] - g_shots["xd31_goals_against"]
    g_shots["xd31_Goals_Prevented_xGOT"] = g_shots["xd31_xGOT_against"] - g_shots["xd31_goals_against"]
    g_shots["xd31_Goals_Prevented_xG"] = g_shots["xd31_xG_against"] - g_shots["xd31_goals_against"]
    g_shots["xd31_Goals_Prevented_xDanger"] = g_shots["xd31_xDanger_against"] - g_shots["xd31_goals_against"]

    # 2. Actions & Build-Up xDanger Added
    out = g_shots
    if actions_p.exists():
        a_cols = ["player_id", "position", "action_type", "result", "xd_added", "net_added", "xshot"]
        acts = pd.read_parquet(actions_p, columns=a_cols)
        gk_acts = acts[acts["position"].astype(str).str.upper().str.contains("GOAL|GK", na=False)].copy()
        gk_acts["gk_id"] = gk_acts["player_id"].astype(str)
        gk_acts["is_buildup"] = gk_acts["action_type"].isin(["PASS", "DRIBBLE", "GOAL_KICK"])
        g_acts = (
            gk_acts.groupby("gk_id", as_index=False)
            .agg(
                xd31_actions=("action_type", "count"),
                xd31_xd_added=("xd_added", "sum"),
                xd31_net_added=("net_added", "sum"),
                xd31_buildup_xd_added=("xd_added", lambda s: float(s[gk_acts.loc[s.index, "is_buildup"]].sum())),
            )
        )
        out = out.merge(g_acts, on="gk_id", how="outer")

    # 3. xPass (Passing Expected Completion)
    if passes_p.exists():
        p_cols = ["player_id", "position", "xpass", "result"]
        try:
            passes = pd.read_parquet(passes_p, columns=p_cols)
        except Exception:
            passes = pd.read_parquet(passes_p)
        gk_p = passes[passes["position"].astype(str).str.upper().str.contains("GOAL|GK", na=False)].copy()
        gk_p["gk_id"] = gk_p["player_id"].astype(str)
        if "result" in gk_p.columns:
            gk_p["pass_ok"] = gk_p["result"].astype(str).str.lower().isin(["success", "1", "true", "complete"]).astype(int)
        else:
            gk_p["pass_ok"] = np.nan
        g_pass = (
            gk_p.groupby("gk_id", as_index=False)
            .agg(
                xd31_passes=("xpass", "count"),
                xd31_xPass_sum=("xpass", "sum"),
                xd31_xPass_avg=("xpass", "mean"),
                xd31_pass_actual=("pass_ok", "mean"),
            )
        )
        g_pass["xd31_pass_over_exp_pct"] = (g_pass["xd31_pass_actual"] - g_pass["xd31_xPass_avg"]) * 100.0
        out = out.merge(g_pass, on="gk_id", how="left")

    # 4. Match Rating & gk_name mapping
    if ratings_p.exists():
        r_cols = ["player_id", "player", "position", "rating"]
        try:
            rats = pd.read_parquet(ratings_p, columns=r_cols)
            gk_r = rats[rats["position"].astype(str).str.upper().str.contains("GOAL|GK", na=False)].copy()
            gk_r["gk_id"] = gk_r["player_id"].astype(str)
            g_rat = (
                gk_r.groupby("gk_id", as_index=False)
                .agg(gk_name=("player", "first"), xd31_match_rating=("rating", "mean"))
            )
            out = out.merge(g_rat, on="gk_id", how="left")
        except Exception:
            pass

    if "gk_name" not in out.columns and actions_p.exists():
        acts_names = pd.read_parquet(actions_p, columns=["player_id", "player_name", "position"])
        gk_n = acts_names[acts_names["position"].astype(str).str.upper().str.contains("GOAL|GK", na=False)].copy()
        gk_n["gk_id"] = gk_n["player_id"].astype(str)
        gk_n = gk_n.groupby("gk_id", as_index=False)["player_name"].first().rename(columns={"player_name": "gk_name"})
        out = out.merge(gk_n, on="gk_id", how="left")

    return out

"""Export a formatted multi-sheet Excel scouting workbook per league."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _style_sheet(ws: Any, df: pd.DataFrame) -> None:
    header_fill = PatternFill(start_color="172125", end_color="172125", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="F3F6F7")
    alt_fill = PatternFill(start_color="F3F6F7", end_color="F3F6F7", fill_type="solid")
    body_font = Font(name="Calibri", size=10, color="172125")

    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(max(1, len(df.columns)))}{len(df) + 1}"

    for col_idx, col_name in enumerate(df.columns, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        max_len = len(str(col_name))
        for row_idx in range(2, len(df) + 2):
            c = ws.cell(row=row_idx, column=col_idx)
            c.font = body_font
            if row_idx % 2 == 1:
                c.fill = alt_fill
            val = c.value
            if isinstance(val, float):
                c.number_format = "0.00" if abs(val) < 100 else "#,##0.0"
                max_len = max(max_len, 8)
            elif val is not None:
                max_len = max(max_len, min(len(str(val)), 32))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 34)
    ws.row_dimensions[1].height = 24


def export_league_excel(
    all_gks: pd.DataFrame,
    tm_raw: pd.DataFrame,
    eval_rows: list[dict[str, Any]],
    out_path: Path,
) -> Path:
    """Write a multi-sheet GK scouting workbook to `out_path`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def _pick(cols: list[str]) -> pd.DataFrame:
        existing = [c for c in cols if c in all_gks.columns]
        return all_gks[existing].copy()

    sheets: dict[str, pd.DataFrame] = {
        "Overview & Scouting": _pick([
            "Rank_All", "gk_name", "tm_club", "tm_age", "tm_height_cm", "tm_foot",
            "tm_market_value_raw", "tm_contract", "matches", "minutes", "clean_sheets",
            "Overall_GK_Rating", "Scouting_Value_Score", "Archetype",
            "Shot_Stopping_Index", "In_Possession_Index", "Proactive_Box_Index", "Ball_Control_Index",
            "Rating_ShotStopping", "Rating_Passing", "Rating_Distribution", "Rating_BuildUp",
            "Rating_Sweeping", "Rating_LeavingLine", "Rating_BallHandling", "Rating_Claiming",
            "Rating_ReboundSaves", "Rating_1v1", "xd31_match_rating",
        ]),
        "Shot-Stopping & xDanger": _pick([
            "gk_name", "tm_club", "minutes", "shots_faced", "saves", "goals_conceded",
            "Save_pct", "xSave_pct", "Save_pct_above_exp", "PSxG_faced", "GSAA",
            "GSAA_p90", "GSAA_per_100_SoT", "GSAA_GK_Left", "GSAA_GK_Center", "GSAA_GK_Right",
            "GSAA_Low", "GSAA_High", "GSAA_NearPost", "GSAA_FarPost",
            "xd31_shots_faced", "xd31_sot_faced", "xd31_goals_against",
            "xd31_xG_against", "xd31_xDanger_against", "xd31_PSxG_against", "xd31_xGOT_against",
            "xd31_GSAA", "xd31_Goals_Prevented_xGOT", "xd31_Goals_Prevented_xG", "xd31_Goals_Prevented_xDanger",
            "penalties_faced", "penalties_saved", "Rating_ShotStopping",
        ]),
        "Passing & Build-Up": _pick([
            "gk_name", "tm_club", "minutes", "passes_att", "passes_cmp", "pass_pct",
            "xd31_xPass_avg", "xd31_pass_over_exp_pct",
            "short_passes_att", "short_pass_pct", "med_passes_att", "med_pass_pct",
            "long_passes_att", "long_pass_pct", "prog_passes", "prog_passes_p90",
            "opp_half_passes", "final_third_passes", "goal_kicks_att", "goal_kicks_cmp_pct",
            "goal_kick_avg_len_m", "throws_att", "throws_cmp_pct", "launch_pct",
            "touches_p90", "short_pass_share_pct", "buildup_passes_p90", "buildup_retention_pct",
            "gk_carries_p90", "xd31_xd_added", "xd31_net_added", "xd31_buildup_xd_added",
            "Rating_Passing", "Rating_Distribution", "Rating_BuildUp",
        ]),
        "Sweeping & Leaving Line": _pick([
            "gk_name", "tm_club", "minutes", "sweep_opps_faced", "sweeps_attempted",
            "xSweep_Attempt_sum", "Sweeps_Above_Exp", "Sweeps_Above_Exp_p90",
            "sweeps_successful", "sweep_success_pct", "avg_gk_action_x_m",
            "actions_outside_6yd_p90", "actions_outside_18yd_p90", "line_aggression_pct", "smothers",
            "Rating_Sweeping", "Rating_LeavingLine",
        ]),
        "Claiming & Handling": _pick([
            "gk_name", "tm_club", "minutes", "box_crosses_faced", "cross_interventions",
            "clean_claims", "xClaim_Clean_sum", "Clean_Claims_Above_Exp", "Clean_Claims_Above_Exp_p90",
            "punches", "cross_command_pct", "clean_catches_176", "clean_catch_rate_pct",
            "keeper_pickups_52", "gk_errors_51", "ball_security_pct",
            "Rating_Claiming", "Rating_BallHandling",
        ]),
        "Rebounds & 1v1": _pick([
            "gk_name", "tm_club", "minutes", "gk_saves_total", "parried_safe_173",
            "parried_danger_174", "opp_shot_within_5s", "danger_rebounds", "xRebound_Danger_sum",
            "Danger_Rebounds_Prevented", "Clean_Catches_Above_Exp",
            "duels_1v1", "duels_1v1_won", "x1v1_win_sum", "OneOnOne_Won_Above_Exp", "smothers",
            "Rating_ReboundSaves", "Rating_1v1",
        ]),
        "Next-Gen Models": _pick([
            "gk_name", "tm_club", "minutes",
            "xPrevent_Total", "Sweep_xPrevent", "Cross_xPrevent",
            "Expected_Rebound_xG", "Actual_Rebound_xG", "Rebound_xG_Saved",
            "xPass_GK_pct", "Pass_OE_GK_pct", "Expected_Turnover_xG", "Turnover_xG_Conceded", "Turnover_Risk_Saved",
            "Claim_Decision_IQ_pct", "Claim_Decision_Value",
            "Scramble_Shots", "Scramble_GSAA",
            "Clutch_GSAA", "Clutch_Delta", "PAAE_Points_Added",
        ]),
        "Transfermarkt Profiles": tm_raw.copy() if not tm_raw.empty else pd.DataFrame(),
        "Model Validation": pd.DataFrame(eval_rows) if eval_rows else pd.DataFrame(),
    }

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        for sname, sdf in sheets.items():
            if sdf.empty:
                sdf = pd.DataFrame({"info": ["No data"]})
            sdf.to_excel(writer, sheet_name=sname[:31], index=False)
            _style_sheet(writer.sheets[sname[:31]], sdf)

    return out_path

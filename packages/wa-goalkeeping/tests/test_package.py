"""Unit and smoke tests for the `wa_goalkeeping` (`wa-goalkeeping`) package."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
import pytest

import wa_goalkeeping as gk
from wa_goalkeeping.excel_export import export_league_excel
from wa_goalkeeping.opta_parser import _shot_geometry
from wa_goalkeeping.scouting_metrics import _calibrate_0_100, _eb_shrink
from wa_goalkeeping.transfermarkt import parse_market_value_eur
from wa_goalkeeping.xsave_model import (
    add_gk_perspective_columns,
    build_gk_perspective_table,
    expected_calibration_error,
)


def test_public_exports() -> None:
    assert gk.__version__ == "1.0.0"
    for sym in gk.__all__:
        assert hasattr(gk, sym)


def test_shot_geometry_center_penalty_spot() -> None:
    dist, angle = _shot_geometry(89.5, 50.0)
    assert 10.5 <= dist <= 11.5
    assert 0.55 <= angle <= 0.75


def test_market_value_parser() -> None:
    assert parse_market_value_eur("€4.00M") == 4_000_000.0
    assert parse_market_value_eur("€700.0K") == 700_000.0
    assert parse_market_value_eur("-") == 0.0


def test_ece_perfect_calibration() -> None:
    y = np.array([0, 0, 1, 1])
    p = np.array([0.0, 0.0, 1.0, 1.0])
    assert expected_calibration_error(y, p, n_bins=2) == 0.0


def test_eb_shrink_and_calibration() -> None:
    raw = pd.Series([1.0, 19.0])
    exposure = pd.Series([5.0, 95.0])
    shrunk = _eb_shrink(raw, exposure, prior_strength=25.0)
    assert shrunk[0] < shrunk[1]  # same raw rate (0.20), smaller sample shrunk more strongly toward 0

    vals = pd.Series([-2.0, 0.0, 2.0, 10.0])
    qual = pd.Series([True, True, True, False])
    cal = _calibrate_0_100(vals, qual)
    assert cal.min() >= 35.0
    assert cal.max() <= 99.0
    assert cal.iloc[1] == pytest.approx(68.0, abs=0.1)


def test_gk_perspective_columns_and_table() -> None:
    scored = pd.DataFrame(
        {
            "gk_id": ["gk1", "gk1", "gk2"],
            "gk_name": ["Keeper A", "Keeper A", "Keeper B"],
            "match_id": ["m1", "m2", "m1"],
            "y": [50.0, 40.0, 60.0],
            "goal_y": [54.0, 46.0, 50.0],
            "goal_z": [5.0, 32.0, 18.0],
            "is_saved": [1, 1, 0],
            "is_goal": [0, 0, 1],
            "xSave": [0.70, 0.50, 0.80],
            "PSxG": [0.30, 0.50, 0.20],
            "dist_m": [14.0, 18.0, 10.0],
        }
    )
    with_persp = add_gk_perspective_columns(scored)
    assert set(with_persp["gk_zone_lr"]).issubset({"GK_Left", "GK_Center", "GK_Right"})
    assert set(with_persp["gk_zone_height"]).issubset({"Low", "Mid", "High"})

    table = build_gk_perspective_table(with_persp)
    assert len(table) == 2
    row_a = table.loc[table["gk_id"] == "gk1"].iloc[0]
    assert row_a["saves"] == 2
    assert row_a["GSAA"] == pytest.approx(0.80, abs=1e-6)
    assert row_a["Save_pct"] == pytest.approx(100.0)


def test_export_league_excel_creates_workbook(tmp_path: Path) -> None:
    all_gks = pd.DataFrame(
        {
            "Rank_All": [1],
            "gk_name": ["Keeper A"],
            "tm_club": ["Club X"],
            "tm_age": [24],
            "minutes": [900.0],
            "Overall_GK_Rating": [81.5],
            "Scouting_Value_Score": [84.0],
            "Archetype": ["Complete Modern GK"],
        }
    )
    tm_raw = pd.DataFrame({"tm_name": ["Keeper A"], "tm_club": ["Club X"], "tm_age": [24]})
    eval_rows = [{"name": "xSave", "best_family": "LightGBM", "n_samples": 100, "roc_auc": 0.78}]
    out_path = tmp_path / "out" / "gk_test.xlsx"

    result = export_league_excel(all_gks=all_gks, tm_raw=tm_raw, eval_rows=eval_rows, out_path=out_path)
    assert result.exists()
    wb = openpyxl.load_workbook(result)
    assert "Overview & Scouting" in wb.sheetnames


def test_xdanger_missing_dir_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        gk.extract_xdanger_gk_metrics("Eredivisie 2026-2027", xd_root=tmp_path)

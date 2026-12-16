"""Unit and smoke tests for the `wa_goalkeeping` (`wa-goalkeeping`) package."""
from __future__ import annotations

import numpy as np

import wa_goalkeeping as gk
from wa_goalkeeping.opta_parser import _shot_geometry
from wa_goalkeeping.transfermarkt import parse_market_value_eur
from wa_goalkeeping.xsave_model import expected_calibration_error


def test_public_exports() -> None:
    assert gk.__version__ == "1.0.0"
    for sym in (
        "parse_all_matches",
        "train_and_score_all",
        "extract_xsave_dataset",
        "train_elite_xsave",
        "build_gk_perspective_table",
        "scrape_league_gks",
        "extract_xdanger_gk_metrics",
        "export_league_excel",
    ):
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

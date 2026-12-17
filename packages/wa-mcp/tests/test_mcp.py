"""Tests for the unified `wa-mcp` server."""
from __future__ import annotations

from pathlib import Path

import wa_mcp
from wa_mcp.server import (
    mcp,
    setpieces_corner_report,
    setpieces_export_report,
    setpieces_summary,
    setpieces_team_ratings,
)

SAMPLE_MATCH = (
    Path(__file__).resolve().parents[2]
    / "wa-setpieces"
    / "tests"
    / "data"
    / "sample_match.json"
)


def test_mcp_server_registers_all_tools() -> None:
    assert wa_mcp.__version__ == "1.0.0"
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    assert {
        "setpieces_summary",
        "setpieces_team_ratings",
        "setpieces_corner_report",
        "setpieces_export_report",
        "gk_xsave_leaderboard",
        "gk_expected_models",
        "gk_scouting_table",
    }.issubset(tool_names)


def test_setpieces_tools_on_sample_match(tmp_path: Path) -> None:
    res = setpieces_summary(str(SAMPLE_MATCH), provider="opta", load_type="match")
    assert res["n_events"] > 0
    assert len(res["rows"]) > 0

    ratings = setpieces_team_ratings(str(SAMPLE_MATCH), set_piece_type="corner")
    assert ratings["set_piece_type"] == "corner"
    assert len(ratings["ratings"]) > 0

    corners = setpieces_corner_report(str(SAMPLE_MATCH))
    assert len(corners["rows"]) > 0

    out_html = tmp_path / "report.html"
    exported = setpieces_export_report(str(SAMPLE_MATCH), str(out_html))
    assert Path(exported["saved_path"]).exists()

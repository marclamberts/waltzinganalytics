"""Unified MCP server for `wa-setpieces` and `wa-goalkeeping`.

Supports:
- `stdio` (Claude Desktop, Claude Code, Gemini CLI, Antigravity)
- `streamable-http` / `sse` (ChatGPT remote HTTPS connectors & remote MCP clients)
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pandas as pd
from mcp.server.mcpserver import MCPServer

mcp = MCPServer(
    name="waltzinganalytics",
    instructions=(
        "Football analytics tools from Waltzing Analytics: set-piece analysis "
        "(wa_setpieces) and goalkeeper scouting/expected models (wa_goalkeeping)."
    ),
)


def _df_to_records(df: pd.DataFrame, limit: int = 25) -> list[dict[str, Any]]:
    """Convert a DataFrame slice into JSON-safe records."""
    if df is None or df.empty:
        return []
    sub = df.head(max(1, int(limit))).copy()
    sub = sub.where(pd.notna(sub), None)
    records: list[dict[str, Any]] = []
    for row in sub.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if hasattr(v, "item"):
                v = v.item()
            if isinstance(v, float) and pd.isna(v):
                v = None
            clean[str(k)] = v
        records.append(clean)
    return records


# ---------------------------------------------------------------------------
# wa-setpieces tools
# ---------------------------------------------------------------------------


@mcp.tool()
def setpieces_summary(
    path: str,
    provider: str = "opta",
    load_type: str = "match",
    limit: int = 25,
) -> dict[str, Any]:
    """Load Opta, StatsBomb, or IMPECT data and return per-team set-piece summary counts.

    Args:
        path: Path to a match file (type='match') or season folder (type='season').
        provider: Event data provider ('opta', 'statsbomb', or 'impect').
        load_type: 'match' for a single file or 'season' for a folder.
        limit: Maximum rows to return.
    """
    import wa_setpieces as ws

    events = ws.load_matches(path, provider=provider, type=load_type)
    summary = ws.set_piece_summary(events)
    return {
        "n_events": int(len(events)),
        "rows": _df_to_records(summary, limit=limit),
    }


@mcp.tool()
def setpieces_team_ratings(
    path: str,
    provider: str = "opta",
    load_type: str = "match",
    set_piece_type: str = "corner",
    limit: int = 25,
) -> dict[str, Any]:
    """Run the set-piece workflow and return benchmarked 0-100 team ratings.

    Args:
        path: Path to a match file or season folder.
        provider: 'opta', 'statsbomb', or 'impect'.
        load_type: 'match' or 'season'.
        set_piece_type: e.g. 'corner', 'free_kick', 'throw_in', 'penalty', 'goal_kick'.
        limit: Maximum rows to return.
    """
    import wa_setpieces as ws

    events = ws.load_matches(path, provider=provider, type=load_type)
    wf = ws.run_workflow(events, set_piece_type=set_piece_type)
    return {
        "set_piece_type": set_piece_type,
        "ratings": _df_to_records(wf.team_rating, limit=limit),
        "report": _df_to_records(wf.report, limit=limit),
    }


@mcp.tool()
def setpieces_corner_report(
    path: str,
    provider: str = "opta",
    load_type: str = "match",
    limit: int = 25,
) -> dict[str, Any]:
    """Return a corner scouting report (deliveries, zones, outcomes, second phases, shots/goals)."""
    import wa_setpieces as ws

    events = ws.load_matches(path, provider=provider, type=load_type)
    report = ws.corner_report(events)
    return {"rows": _df_to_records(report, limit=limit)}


@mcp.tool()
def setpieces_export_report(
    path: str,
    out_html: str,
    provider: str = "opta",
    load_type: str = "match",
    title: str = "Waltzing Analytics — Set-Piece Report",
) -> dict[str, Any]:
    """Generate a standalone HTML set-piece report and return the output file path."""
    import wa_setpieces as ws
    from wa_setpieces.reporting import write_html_report

    events = ws.load_matches(path, provider=provider, type=load_type)
    tables = {
        "Set-Piece Summary": ws.set_piece_summary(events),
        "Corner Report": ws.corner_report(events),
    }
    saved = write_html_report(out_html, title=title, tables=tables)
    return {"saved_path": str(Path(saved).resolve())}


# ---------------------------------------------------------------------------
# wa-goalkeeping tools
# ---------------------------------------------------------------------------


@mcp.tool()
def gk_xsave_leaderboard(
    data_dir: str,
    min_shots: int = 5,
    limit: int = 25,
) -> dict[str, Any]:
    """Train the 46-feature Post-Shot xSave ensemble on Opta JSONs and return the GSAA leaderboard."""
    import wa_goalkeeping as gk

    xsave_raw = gk.extract_xsave_dataset(data_dir)
    xsave_scored, report = gk.train_elite_xsave(xsave_raw)
    parsed = gk.parse_all_matches(data_dir)
    gk_xsave = gk.build_gk_perspective_table(xsave_scored, parsed.gk_summary)
    filtered = gk_xsave[gk_xsave["shots_faced"] >= min_shots].sort_values("GSAA", ascending=False)
    return {
        "n_samples": report.n_samples,
        "save_rate": round(float(report.save_rate), 4),
        "ensemble_weights": report.ensemble_weights,
        "ensemble_metrics": report.ensemble_metrics,
        "leaderboard": _df_to_records(filtered, limit=limit),
    }


@mcp.tool()
def gk_expected_models(data_dir: str) -> dict[str, Any]:
    """Parse Opta GK actions and train/validate xSave, xRebound, x1v1, xSweep, and xClaim."""
    import wa_goalkeeping as gk

    parsed = gk.parse_all_matches(data_dir)
    scored = gk.train_and_score_all(
        shots=parsed.shots,
        saves=parsed.saves,
        oneonones=parsed.oneonones,
        sweep_opps=parsed.sweep_opps,
        crosses=parsed.crosses,
    )
    return {
        "models": [asdict(e) for e in scored.evals],
    }


@mcp.tool()
def gk_scouting_table(
    data_dir: str,
    league: str | None = None,
    min_minutes: float = 270.0,
    limit: int = 25,
    out_xlsx: str | None = None,
) -> dict[str, Any]:
    """Build the 9-pillar Empirical-Bayes GK scouting table (and optionally export an Excel workbook)."""
    import wa_goalkeeping as gk

    xsave_raw = gk.extract_xsave_dataset(data_dir)
    xsave_scored, _ = gk.train_elite_xsave(xsave_raw)
    parsed = gk.parse_all_matches(data_dir)
    gk_xsave = gk.build_gk_perspective_table(xsave_scored, parsed.gk_summary)
    scored = gk.train_and_score_all(
        shots=parsed.shots,
        saves=parsed.saves,
        oneonones=parsed.oneonones,
        sweep_opps=parsed.sweep_opps,
        crosses=parsed.crosses,
    )
    opta_detail = gk.extract_detailed_gk_opta_metrics(data_dir)

    xd31_df = pd.DataFrame(columns=["gk_name"])
    if league:
        try:
            xd31_df = gk.extract_xdanger_gk_metrics(league)
        except Exception:
            xd31_df = pd.DataFrame(columns=["gk_name"])

    tm_raw = pd.DataFrame()
    tm_matched = pd.DataFrame(columns=["gk_name"])

    all_gks, qual_gks = gk.build_master_scouting_table(
        opta_detail=opta_detail,
        gk_xsave=gk_xsave,
        saves_df=scored.saves,
        oneonones_df=scored.oneonones,
        sweeps_df=scored.sweep_opps,
        crosses_df=scored.crosses,
        xdanger_df=xd31_df,
        tm_matched_df=tm_matched,
        min_minutes_qualified=min_minutes,
    )

    saved_xlsx: str | None = None
    if out_xlsx:
        saved = gk.export_league_excel(
            all_gks=all_gks,
            tm_raw=tm_raw,
            eval_rows=[vars(e) for e in scored.evals],
            out_path=Path(out_xlsx),
        )
        saved_xlsx = str(saved.resolve())

    return {
        "n_qualified": int(len(qual_gks)),
        "n_all": int(len(all_gks)),
        "saved_xlsx": saved_xlsx,
        "qualified_gks": _df_to_records(qual_gks, limit=limit),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Waltzing Analytics MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="MCP transport (stdio for local Claude/Gemini, streamable-http for ChatGPT/remote)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for HTTP transports")
    parser.add_argument("--port", type=int, default=8000, help="Bind port for HTTP transports")
    args = parser.parse_args(argv)

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()

"""Waltzing Analytics Goalkeeper Scouting & Expected-Models Package."""
from __future__ import annotations

from .advanced_models import AdvancedEval, compute_all_advanced_gk_models
from .excel_export import export_league_excel
from .models import ModelEvalResult, ScoredEredivisieData, train_and_score_all
from .opta_parser import ParsedEredivisieData, parse_all_matches
from .pitch_events import extract_gk_spatial_bundles
from .scouting_metrics import build_master_scouting_table, extract_detailed_gk_opta_metrics
from .transfermarkt import match_opta_to_tm, scrape_league_gks
from .xdanger_integration import extract_xdanger_gk_metrics, run_xdanger_for_league
from .xsave_model import (
    XSaveReport,
    add_gk_perspective_columns,
    build_gk_perspective_table,
    extract_xsave_dataset,
    train_elite_xsave,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "AdvancedEval",
    "ModelEvalResult",
    "ParsedEredivisieData",
    "ScoredEredivisieData",
    "XSaveReport",
    "add_gk_perspective_columns",
    "build_gk_perspective_table",
    "build_master_scouting_table",
    "compute_all_advanced_gk_models",
    "export_league_excel",
    "extract_detailed_gk_opta_metrics",
    "extract_gk_spatial_bundles",
    "extract_xdanger_gk_metrics",
    "extract_xsave_dataset",
    "match_opta_to_tm",
    "parse_all_matches",
    "run_xdanger_for_league",
    "scrape_league_gks",
    "train_and_score_all",
    "train_elite_xsave",
]

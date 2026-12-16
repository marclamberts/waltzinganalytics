"""Command-line entrypoints for `wa-goalkeeping` (`wa-goalkeeping-scout`, `wa-goalkeeping-xsave`, `wa-goalkeeping-visuals`)."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _run_root_script(script_name: str) -> None:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    script_path = ROOT_DIR / "scripts" / script_name
    if not script_path.exists():
        raise FileNotFoundError(f"Expected script at {script_path}")
    sys.argv[0] = str(script_path)
    runpy.run_path(str(script_path), run_name="__main__")


def main_scout() -> None:
    """Run the full multi-league Opta + Transfermarkt + xDanger 3.1 GK Scouting Agent."""
    _run_root_script("run_scouting_agent.py")


def main_xsave() -> None:
    """Train, validate, and render Fog diagnostics for the 46-feature xSave ensemble."""
    _run_root_script("run_xsave.py")


def main_visuals() -> None:
    """Render all Waltzing Analytics Fog scouting and pitch visuals."""
    _run_root_script("run_more_visuals.py")
    _run_root_script("run_pitch_visuals_fog.py")

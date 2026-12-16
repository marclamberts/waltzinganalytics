"""Extract per-GK spatial pitch events (shots, pass vectors, sweeping/claiming actions)
for interactive pitch visuals in GK Scouting.app and static Fog charts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .opta_parser import _parse_lineups_and_gks, _qmap, _to_float


def extract_gk_spatial_bundles(
    data_dir: Path,
    xsave_shots: pd.DataFrame,
    max_passes_per_gk: int = 140,
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return {gk_id: {'shots': [...], 'passes': [...], 'actions': [...]}}."""
    bundles: dict[str, dict[str, list[dict[str, Any]]]] = {}

    def _ensure(gid: str) -> dict[str, list[dict[str, Any]]]:
        if gid not in bundles:
            bundles[gid] = {"shots": [], "passes": [], "actions": []}
        return bundles[gid]

    # 1. Shots faced (from scored xSave dataframe, already in GK perspective)
    for _, r in xsave_shots.iterrows():
        gid = str(r.get("gk_id") or "")
        if not gid:
            continue
        _ensure(gid)["shots"].append(
            {
                "x": round(float(r["x"]), 1),
                "y": round(float(r["y"]), 1),
                "gm_y": round(float(r.get("gm_y_gk_m", 0.0)), 2),
                "gm_z": round(float(r.get("gm_z_gk_m", 0.8)), 2),
                "xSave": round(float(r.get("xSave", 0.5)), 3),
                "saved": int(r.get("is_saved", 0)),
            }
        )

    # 2. Passes & Sweeping/Claiming/Line actions from raw Opta JSONs
    for fpath in sorted(data_dir.glob("*.json")):
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        events = raw.get("event", [])
        if not events:
            continue
        _, _, gk_ids, _ = _parse_lineups_and_gks(events)
        for e in events:
            pid = str(e.get("playerId") or "")
            if pid not in gk_ids:
                continue
            tid = e.get("typeId")
            qm = _qmap(e)
            ex = float(e.get("x", 5.0))
            ey = float(e.get("y", 50.0))

            if tid == 1:
                b = _ensure(pid)
                if len(b["passes"]) < max_passes_per_gk:
                    ex2 = _to_float(qm.get(140), ex)
                    ey2 = _to_float(qm.get(141), ey)
                    b["passes"].append(
                        {
                            "x": round(ex, 1),
                            "y": round(ey, 1),
                            "ex": round(ex2, 1),
                            "ey": round(ey2, 1),
                            "ok": int(e.get("outcome", 0) == 1),
                            "gk_kick": int(124 in qm),
                            "throw": int(123 in qm),
                        }
                    )
            elif tid in (11, 41, 54, 59) or (tid in (7, 8, 12, 49) and (ex > 16.5 or ey < 21.1 or ey > 78.9)):
                kind = (
                    "sweep"
                    if tid == 59
                    else ("smother" if tid == 54 else ("claim" if tid == 11 else ("punch" if tid == 41 else "oob")))
                )
                _ensure(pid)["actions"].append(
                    {
                        "x": round(ex, 1),
                        "y": round(ey, 1),
                        "kind": kind,
                        "ok": int(e.get("outcome", 1) == 1),
                    }
                )

    return bundles

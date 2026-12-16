"""Automated GK Scouting Agent:
1. Scrapes latest Opta Scoresway match JSONs -> /Users/marclamberts/Event data/<League>/
2. Extracts xDanger 3.1 metrics (xG, xDanger, PSxG, xGOT, GSAA, Goals Prevented, xPass, xd_added)
3. Scrapes Transfermarkt GK profiles (club, age, height, foot, market value, contract)
4. Trains/scores all 5 expected models + 9-pillar GK scouting metrics, indexes & ratings
5. Exports formatted Excel workbook per league + JSON bundle for GK Scouting.app
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import requests

# Allow importing Opta scraper from eredivisie-opta-pipeline
PIPELINE_SRC = Path("/Users/marclamberts/Downloads/Agents/eredivisie-opta-pipeline/src")
if str(PIPELINE_SRC) not in sys.path:
    sys.path.insert(0, str(PIPELINE_SRC))

from eredivisie_pipeline.scraper import download_new_events, fetch_schedule, write_matches_csv  # noqa: E402
from wa_goalkeeping.advanced_models import compute_all_advanced_gk_models  # noqa: E402
from wa_goalkeeping.excel_export import export_league_excel  # noqa: E402
from wa_goalkeeping.models import train_and_score_all  # noqa: E402
from wa_goalkeeping.opta_parser import parse_all_matches  # noqa: E402
from wa_goalkeeping.pitch_events import extract_gk_spatial_bundles  # noqa: E402
from wa_goalkeeping.scouting_metrics import build_master_scouting_table, extract_detailed_gk_opta_metrics  # noqa: E402
from wa_goalkeeping.transfermarkt import match_opta_to_tm, scrape_league_gks  # noqa: E402
from wa_goalkeeping.xdanger_integration import extract_xdanger_gk_metrics, run_xdanger_for_league  # noqa: E402
from wa_goalkeeping.xsave_model import build_gk_perspective_table, extract_xsave_dataset, train_elite_xsave  # noqa: E402

LEAGUE_CONFIGS = {
    "Eredivisie 2026-2027": {
        "tmcl": "56cvval3nf96u0bf9rzs9h6vo",
        "raw_dir": Path("/Users/marclamberts/Event data/Eredivisie"),
        "slug": "Eredivisie_2026_2027",
    },
    "Jupiler Pro League 2026-2027": {
        "tmcl": "5ysazl26p4ksxbonjpbamevpw",
        "raw_dir": Path("/Users/marclamberts/Event data/Jupiler Pro League"),
        "slug": "Jupiler_Pro_League_2026_2027",
    },
}

OUT_ROOT = Path(__file__).resolve().parent / "output"
DL_ROOT = Path("/Users/marclamberts/Downloads/Eredivisie_GK_Models")
APP_SUPPORT_LEAGUES = Path.home() / "Library" / "Application Support" / "GKScouting" / "leagues"


def run_agent(
    league: str = "Eredivisie 2026-2027",
    skip_scrape: bool = False,
    skip_tm: bool = False,
    run_xdanger: bool = False,
) -> Path:
    cfg = LEAGUE_CONFIGS[league]
    raw_dir: Path = cfg["raw_dir"]
    slug: str = cfg["slug"]
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    DL_ROOT.mkdir(parents=True, exist_ok=True)
    APP_SUPPORT_LEAGUES.mkdir(parents=True, exist_ok=True)

    # 1. Opta Scraper
    if not skip_scrape:
        print(f"[1/6] Scraping Opta {league} -> {raw_dir}...")
        sess = requests.Session()
        rows = fetch_schedule(sess, cfg["tmcl"])
        write_matches_csv(raw_dir, league, cfg["tmcl"], rows)
        new_evs = download_new_events(sess, rows, raw_dir, settle_hours=2.5, max_workers=8)
        print(f"      Downloaded {len(new_evs)} new matches (total JSONs: {len(list(raw_dir.glob('*.json')))})")
    else:
        print(f"[1/6] Skipping Opta scrape; using {len(list(raw_dir.glob('*.json')))} JSONs in {raw_dir}")

    # 2. xDanger 3.1
    if run_xdanger:
        print(f"[2/6] Running xDanger 3.1 for {league}...")
        run_xdanger_for_league(league)
    else:
        print(f"[2/6] Reading xDanger 3.1 gold metrics for {league}...")
    xd31_df = extract_xdanger_gk_metrics(league)

    # 3. Transfermarkt Scraper
    tm_cache = OUT_ROOT / f"transfermarkt_{slug}.csv"
    if not skip_tm or not tm_cache.exists():
        print(f"[3/6] Scraping Transfermarkt {league} goalkeepers...")
        tm_raw = scrape_league_gks(league, cache_path=tm_cache)
    else:
        print(f"[3/6] Loading cached Transfermarkt profiles from {tm_cache}...")
        tm_raw = pd.read_csv(tm_cache)

    # 4. Run 5 Expected Models + Elite 46-Feature xSave
    print("[4/6] Parsing Opta events & scoring 5 GK expected models + elite xSave...")
    parsed = parse_all_matches(raw_dir)
    scored = train_and_score_all(
        shots=parsed.shots,
        saves=parsed.saves,
        oneonones=parsed.oneonones,
        sweep_opps=parsed.sweep_opps,
        crosses=parsed.crosses,
    )
    xsave_raw = extract_xsave_dataset(raw_dir)
    xsave_scored, xsave_rep = train_elite_xsave(xsave_raw, artifact_dir=OUT_ROOT / "xsave")
    gk_xsave = build_gk_perspective_table(xsave_scored, parsed.gk_summary)

    # 5. Granular 9-Pillar Opta Metrics + Master Scouting Table
    print("[5/6] Computing 9-pillar GK scouting metrics, indexes, scores & ratings...")
    opta_detail = extract_detailed_gk_opta_metrics(raw_dir)
    tm_matched = match_opta_to_tm(opta_detail["gk_name"].tolist(), tm_raw)
    all_gks, qual_gks = build_master_scouting_table(
        opta_detail=opta_detail,
        gk_xsave=gk_xsave,
        saves_df=scored.saves,
        oneonones_df=scored.oneonones,
        sweeps_df=scored.sweep_opps,
        crosses_df=scored.crosses,
        xdanger_df=xd31_df,
        tm_matched_df=tm_matched,
        min_minutes_qualified=270.0,
    )

    print("      Running 6 next-gen models (xPrevent, xRebound_Cost, xPressEscape, DecisionIQ, DoubleSave, Clutch PAAE)...")
    adv_df, adv_evals = compute_all_advanced_gk_models(raw_dir, xsave_scored)
    all_gks = all_gks.merge(adv_df, on="gk_id", how="left")
    adv_num = [c for c in adv_df.columns if c != "gk_id"]
    all_gks[adv_num] = all_gks[adv_num].fillna(0.0)
    qual_gks = all_gks[all_gks["minutes"] >= 270.0].copy().reset_index(drop=True)
    qual_gks["Rank_Qualified"] = range(1, len(qual_gks) + 1)

    # 6. Export Excel + CSV + App JSON
    print("[6/6] Exporting Excel workbook & GK Scouting Mac app bundle...")
    eval_rows = [
        {
            "model": e.name,
            "family": e.best_family,
            "n_samples": e.n_samples,
            "positive_rate": round(e.positive_rate, 4),
            "log_loss": round(e.log_loss, 4),
            "baseline_log_loss": round(e.baseline_log_loss, 4),
            "brier_score": round(e.brier_score, 4),
            "roc_auc": round(e.roc_auc, 4),
            "cv_scheme": e.cv_scheme,
        }
        for e in scored.evals
    ]
    eval_rows.append(
        {
            "model": "xSave_Elite_Ensemble (46 features)",
            "family": "Spline_LogReg + HistGB + LightGBM + ExtraTrees",
            "n_samples": xsave_rep.n_samples,
            "positive_rate": round(xsave_rep.save_rate, 4),
            "log_loss": round(xsave_rep.ensemble_metrics["log_loss"], 4),
            "baseline_log_loss": round(xsave_rep.baseline_log_loss, 4),
            "brier_score": round(xsave_rep.ensemble_metrics["brier"], 4),
            "roc_auc": round(xsave_rep.ensemble_metrics["roc_auc"], 4),
            "cv_scheme": "GroupKFold(5, by match_id)",
        }
    )

    for ae in adv_evals:
        eval_rows.append(
            {
                "model": ae.name,
                "family": "HistGB / Counterfactual OOF",
                "n_samples": ae.n_samples,
                "positive_rate": 0.0,
                "log_loss": 0.0,
                "baseline_log_loss": ae.baseline_value,
                "brier_score": 0.0,
                "roc_auc": ae.metric_value if ae.metric_name == "ROC-AUC" else 0.0,
                "cv_scheme": f"GroupKFold(5) · {ae.metric_name}={ae.metric_value}",
            }
        )

    xlsx_name = f"{slug}_GK_Scouting.xlsx"
    xlsx_out = export_league_excel(all_gks, tm_raw, eval_rows, OUT_ROOT / xlsx_name)
    (DL_ROOT / xlsx_name).write_bytes(xlsx_out.read_bytes())

    all_gks.to_csv(OUT_ROOT / f"{slug}_gk_scouting_all.csv", index=False)
    qual_gks.to_csv(OUT_ROOT / f"{slug}_gk_scouting_qualified.csv", index=False)
    (DL_ROOT / f"{slug}_gk_scouting_all.csv").write_bytes((OUT_ROOT / f"{slug}_gk_scouting_all.csv").read_bytes())

    # Clean JSON for SwiftUI Mac App (with spatial pitch bundles per GK)
    spatial_bundles = extract_gk_spatial_bundles(raw_dir, xsave_scored)
    clean_records = json.loads(all_gks.to_json(orient="records"))
    for rec in clean_records:
        b = spatial_bundles.get(str(rec.get("gk_id", "")), {"shots": [], "passes": [], "actions": []})
        rec["pitch_shots"] = b["shots"]
        rec["pitch_passes"] = b["passes"]
        rec["pitch_actions"] = b["actions"]

    app_payload = {
        "league": league,
        "slug": slug,
        "matches_count": len(list(raw_dir.glob("*.json"))),
        "goalkeepers": clean_records,
        "model_validation": eval_rows,
    }
    app_json_path = APP_SUPPORT_LEAGUES / f"{slug}.json"
    app_json_path.write_text(json.dumps(app_payload, indent=2), encoding="utf-8")
    (OUT_ROOT / f"{slug}_app_data.json").write_text(json.dumps(app_payload, indent=2), encoding="utf-8")

    print(f"\nDone! Excel saved to: {xlsx_out} & {DL_ROOT / xlsx_name}")
    print(f"Mac App data updated: {app_json_path}")
    cols = [
        "Rank_Qualified", "gk_name", "tm_club", "tm_age", "tm_market_value_raw",
        "minutes", "Overall_GK_Rating", "Scouting_Value_Score",
        "GSAA", "xd31_xG_against", "xd31_xDanger_against", "xd31_PSxG_against", "xd31_GSAA", "Archetype",
    ]
    print("\n=== TOP 12 QUALIFIED GKs (SCOUTING MASTER TABLE) ===")
    print(qual_gks[cols].head(12).round(2).to_string(index=False))
    return xlsx_out


def main() -> None:
    parser = argparse.ArgumentParser(description="GK Scouting Agent (Opta + xDanger 3.1 + Transfermarkt)")
    parser.add_argument("--league", default="Eredivisie 2026-2027")
    parser.add_argument("--all-leagues", action="store_true")
    parser.add_argument("--skip-scrape", action="store_true")
    parser.add_argument("--skip-tm", action="store_true")
    parser.add_argument("--run-xdanger", action="store_true")
    args = parser.parse_args()
    targets = list(LEAGUE_CONFIGS.keys()) if args.all_leagues else [args.league]
    for lg in targets:
        print(f"\n==================== {lg} ====================")
        run_agent(
            league=lg,
            skip_scrape=args.skip_scrape,
            skip_tm=args.skip_tm,
            run_xdanger=args.run_xdanger,
        )


if __name__ == "__main__":
    main()

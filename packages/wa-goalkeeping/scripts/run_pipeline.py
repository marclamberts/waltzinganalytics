"""End-to-end Eredivisie Opta Goalkeeping Expected Models & Rating Pipeline."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from wa_goalkeeping.models import train_and_score_all
from wa_goalkeeping.opta_parser import parse_all_matches
from wa_goalkeeping.ratings import build_gk_ratings
from wa_goalkeeping.visuals import generate_all_visuals

RAW_OPTA_DIR = Path("/Users/marclamberts/Event data/Eredivisie")
OUT_DIR = Path(__file__).resolve().parent / "output"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    events_out = OUT_DIR / "events"
    events_out.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] Parsing Opta JSONs from {RAW_OPTA_DIR}...")
    parsed = parse_all_matches(RAW_OPTA_DIR)

    print("[2/4] Training & out-of-fold scoring 5 GK expected models...")
    scored = train_and_score_all(
        shots=parsed.shots,
        saves=parsed.saves,
        oneonones=parsed.oneonones,
        sweep_opps=parsed.sweep_opps,
        crosses=parsed.crosses,
    )

    for ev in scored.evals:
        skill = (ev.baseline_log_loss - ev.log_loss) / ev.baseline_log_loss * 100.0
        print(
            f"  - {ev.name}: {ev.best_family} | {ev.cv_scheme} | "
            f"n={ev.n_samples} (pos={ev.positive_rate:.3f}) | "
            f"LogLoss={ev.log_loss:.4f} (base {ev.baseline_log_loss:.4f}, +{skill:.1f}%) | "
            f"Brier={ev.brier_score:.4f} | AUC={ev.roc_auc:.3f}"
        )

    print("[3/4] Computing GK metrics, indexes, scores & ratings...")
    all_gks, qual_gks = build_gk_ratings(
        gk_summary=parsed.gk_summary,
        shots=scored.shots,
        saves=scored.saves,
        oneonones=scored.oneonones,
        sweep_opps=scored.sweep_opps,
        crosses=scored.crosses,
        min_minutes_qualified=270.0,
    )

    # Export datasets & ratings
    scored.shots.to_csv(events_out / "shots_xsave.csv", index=False)
    scored.saves.to_csv(events_out / "saves_xrebound.csv", index=False)
    scored.oneonones.to_csv(events_out / "oneonones_x1v1.csv", index=False)
    scored.sweep_opps.to_csv(events_out / "sweeps_xsweep.csv", index=False)
    scored.crosses.to_csv(events_out / "crosses_xclaim.csv", index=False)

    all_gks.to_csv(OUT_DIR / "eredivisie_gk_ratings_all.csv", index=False)
    qual_gks.to_csv(OUT_DIR / "eredivisie_gk_ratings_qualified.csv", index=False)
    (OUT_DIR / "model_validation_report.json").write_text(
        json.dumps([asdict(e) for e in scored.evals], indent=2), encoding="utf-8"
    )

    print("[4/4] Generating scouting & validation visuals...")
    vis_paths = generate_all_visuals(qual_gks, scored.evals, OUT_DIR / "visuals")
    for p in vis_paths:
        print(f"  - Saved {p}")

    print("\n=== TOP 15 QUALIFIED EREDIVISIE GOALKEEPERS (MIN 270 MINS) ===")
    cols = [
        "Rank_Qualified",
        "gk_name",
        "matches",
        "minutes",
        "Overall_GK_Rating",
        "GKI_Score",
        "GSAA",
        "Danger_Rebounds_Prevented",
        "OneOnOne_Won_Above_Exp",
        "Sweeps_Above_Exp",
        "Clean_Claims_Above_Exp",
        "Archetype",
    ]
    print(qual_gks[cols].head(15).to_string(index=False))


if __name__ == "__main__":
    main()

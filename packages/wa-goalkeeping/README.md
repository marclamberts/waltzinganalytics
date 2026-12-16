# `wa-goalkeeping` (`wa_goalkeeping`)

Waltzing Analytics Goalkeeper Scouting & Expected-Models Python package (`xSave`, `xRebound`, `x1v1`, `xSweep`, `xClaim`, `GSAA`, Transfermarkt matching, `xDanger 3.1` integration, and Excel/visual reporting).

## Install

```bash
pip install wa-goalkeeping
```

Or from source inside the monorepo:

```bash
pip install -e packages/wa-goalkeeping
```

## CLI Commands

```bash
# Run full multi-league Opta + xDanger 3.1 + Transfermarkt + Excel scouting pipeline
wa-goalkeeping-scout --all-leagues

# Run single league (skipping web scrapes to re-score local data)
wa-goalkeeping-scout --league "Eredivisie 2026-2027" --skip-scrape --skip-tm

# Train & diagnose the 46-feature Post-Shot xSave ensemble
wa-goalkeeping-xsave

# Render all Waltzing Analytics Fog scouting & pitch visuals
wa-goalkeeping-visuals
```

## Python API

```python
import wa_goalkeeping as gk

df = gk.extract_xsave_dataset("/path/to/opta_jsons")
scored, report = gk.train_elite_xsave(df)
persp = gk.build_gk_perspective_table(scored)
```

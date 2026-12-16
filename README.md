# Waltzing Analytics

Football analytics Python packages by **Waltzing Analytics** — built for Opta, StatsBomb, and IMPECT event data, tidy pandas workflows, and `mplsoccer` visualizations.

Documentation: [waltzinganalytics.readthedocs.io](https://waltzinganalytics.readthedocs.io)

## Packages

| Package | Import | Description | Path |
|---|---|---|---|
| **`wa-setpieces`** | `import wa_setpieces` | Set-piece metrics, second phases, retention, xT & shot-value models, 0–100 ratings, routine taxonomies, HTML/Excel reports, and `mplsoccer` pitch plots. | [`packages/wa-setpieces`](packages/wa-setpieces) |
| **`wa-goalkeeping`** | `import wa_goalkeeping` | Goalkeeper scouting & expected-models suite: 46-feature Post-Shot `xSave` ensemble, `xRebound`, `x1v1`, `xSweep`, `xClaim`, `GSAA` directional splits, 9-pillar ratings, Transfermarkt & `xDanger 3.1` integration, Fog-style visuals, and Excel export. | [`packages/wa-goalkeeping`](packages/wa-goalkeeping) |

## Installation

```bash
pip install wa-setpieces
pip install wa-goalkeeping
```

Or install either package from source inside this monorepo:

```bash
pip install -e "packages/wa-setpieces[dev,viz,ml,convert,xlsx]"
pip install -e "packages/wa-goalkeeping[dev]"
```

## Running Tests

```bash
pytest packages/wa-setpieces
pytest packages/wa-goalkeeping
```

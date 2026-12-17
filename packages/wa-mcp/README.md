# `wa-mcp`

Unified Model Context Protocol (MCP) server exposing tools from both **`wa-setpieces`** and **`wa-goalkeeping`**, compatible with **Claude**, **Gemini**, and **ChatGPT**.

## Install

```bash
pip install -e packages/wa-setpieces packages/wa-goalkeeping packages/wa-mcp
```

## Available Tools

**Set-pieces (`wa_setpieces`)**
- `setpieces_summary` — per-team set-piece counts, success rates, shots, and goals
- `setpieces_team_ratings` — benchmarked 0–100 team ratings by set-piece type
- `setpieces_corner_report` — corner deliveries, zones, outcomes, and second phases
- `setpieces_export_report` — standalone HTML report export

**Goalkeeping (`wa_goalkeeping`)**
- `gk_xsave_leaderboard` — 46-feature Post-Shot `xSave` ensemble + `GSAA` leaderboard
- `gk_expected_models` — out-of-fold validation for `xSave`, `xRebound`, `x1v1`, `xSweep`, `xClaim`
- `gk_scouting_table` — 9-pillar Empirical-Bayes GK scouting table + optional Excel export

---

## Connect to Claude (Desktop / Code)

Add to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`) or `.mcp.json`:

```json
{
  "mcpServers": {
    "waltzinganalytics": {
      "command": "wa-mcp",
      "args": ["--transport", "stdio"]
    }
  }
}
```

## Connect to Gemini (Gemini CLI / Antigravity)

Add to `~/.gemini/settings.json` (or your Antigravity `mcp_config.json`):

```json
{
  "mcpServers": {
    "waltzinganalytics": {
      "command": "wa-mcp",
      "args": ["--transport", "stdio"]
    }
  }
}
```

## Connect to ChatGPT

ChatGPT requires a **remote HTTPS** MCP endpoint (`streamable-http`). Start the server:

```bash
wa-mcp --transport streamable-http --host 0.0.0.0 --port 8000
```

Expose it over HTTPS (for example, `cloudflared tunnel --url http://localhost:8000` for local testing, or deploy to Cloud Run / Fly.io / Railway) and add the `https://<your-host>/mcp` URL in ChatGPT **Settings → Connectors / MCP**.

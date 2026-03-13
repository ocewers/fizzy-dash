---
name: fizzy-dash
description: |
  Extract data from Fizzy and generate dashboards, reports, and CSV exports for project tracking.
  Use this skill whenever the user wants to: sync Fizzy data locally, generate a Fizzy dashboard or
  report, export Fizzy data to CSV, check Fizzy sync status, analyze Fizzy project data, visualize
  Fizzy board/card/workload statistics, or do any kind of Fizzy data extraction and reporting.
  This skill wraps the fizzy-dash CLI tool — use it even if the user just says "update the dashboard"
  or "how are things looking in Fizzy" or "pull the latest data from Fizzy".
---

# fizzy-dash — Fizzy Data Extraction & Dashboard

A CLI tool that syncs data from Fizzy into local CSV files and generates interactive HTML dashboards with Plotly charts.

## Prerequisites

- **fizzy CLI** must be installed and authenticated (`fizzy auth login`)
- **fizzy-dash** repo must be cloned and dependencies installed (`uv sync` in the repo root)

## Locating the project

The fizzy-dash project directory can be found by resolving this skill's symlink:

```bash
FIZZY_DASH_DIR="$(dirname "$(dirname "$(readlink -f ~/.claude/skills/fizzy-dash/SKILL.md)")")"
```

All `uv run` commands below should be run from that directory.

## Account

All commands need a Fizzy account ID. Provide it via:
- `--account <id>` flag on each command
- `FIZZY_ACCOUNT` environment variable

To find the account ID, run `fizzy identity show` — the account ID is the numeric part of the `slug` field (e.g. slug `"/6174469"` → account ID `6174469`).

If the user hasn't specified an account and you don't know which one to use, look it up with `fizzy identity show` or ask them.

## Commands

### Sync data from Fizzy

```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash sync --account <account_id>
```

Fetches boards, users, tags, columns, cards, steps, and comments from Fizzy and saves them as CSV files in `data/<account_id>/`. Uses incremental sync — only fetches card details for cards that have changed since last sync (based on `last_active_at`).

For a full re-sync ignoring cache:
```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash sync --account <account_id> --full
```

### Generate dashboard

```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash dashboard --account <account_id>
```

Generates a self-contained HTML dashboard at `data/<account_id>/dashboard.html` and opens it in the browser. The dashboard includes:

- Summary cards (boards, open/closed/postponed cards, users, comments, steps)
- Cards per board (stacked bar chart by status)
- Open cards per column (horizontal bar — shows bottlenecks)
- Cards created per week (line chart)
- Activity heatmap (day x hour)
- Workload per person (open cards per assignee)
- Step completion rate (donut chart)
- Tag distribution (if tags are used)

Use `--no-open` to skip opening the browser.

### Export entity to CSV

```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash export <entity> --account <account_id>
```

Outputs the CSV for a specific entity to stdout. Available entities: `boards`, `cards`, `columns`, `comments`, `steps`, `tags`, `users`.

Useful for piping into other tools or quick inspection:
```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash export cards --account <account_id> | head -20
```

### Check sync status

```bash
cd "$FIZZY_DASH_DIR" && uv run fizzy-dash status --account <account_id>
```

Shows a table with record counts per entity and the timestamp of the last sync.

## Data location

Synced data lives in `$FIZZY_DASH_DIR/data/<account_id>/`:
- CSV files per entity (boards.csv, cards.csv, etc.)
- `.sync_state.json` (incremental sync state)
- `dashboard.html` (generated dashboard)

## Typical workflow

1. Sync: pull latest data
2. Dashboard: generate and view
3. Status: verify what was synced

For ongoing use, just run sync + dashboard — the incremental sync makes repeated runs fast.

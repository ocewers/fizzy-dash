# fizzy-dash

Fizzy data extraction & dashboard tool. Syncs data from Fizzy to local CSV files and generates interactive HTML dashboards.

## Prerequisites

- **Python 3.13+** and [uv](https://docs.astral.sh/uv/)
- **fizzy CLI** — installed and authenticated. See [fizzy-cli](https://github.com/basecamp/fizzy-cli) for installation instructions. Run `fizzy auth login` or `fizzy setup` to authenticate.

## Setup

```bash
git clone <this-repo> && cd fizzy-dash
uv sync
```

## Finding your account ID

Use the fizzy CLI to list your accounts:

```bash
fizzy identity show
```

The account ID is the numeric part of the `slug` field (e.g. slug `"/6174469"` → account ID `6174469`).

## Usage

```bash
# Sync data from Fizzy
uv run fizzy-dash sync --account <account_id>

# Generate dashboard (opens in browser)
uv run fizzy-dash dashboard --account <account_id>

# Check sync status
uv run fizzy-dash status --account <account_id>

# Export entity CSV to stdout
uv run fizzy-dash export cards --account <account_id>
```

You can also set `FIZZY_ACCOUNT` as an environment variable instead of passing `--account` each time.

## Claude Code skill

This repo includes a Claude Code skill in `skill/SKILL.md`. It enables Claude to run fizzy-dash commands when you ask about Fizzy dashboards, data extraction, or reporting.

To install, symlink the skill directory into your Claude skills folder:

```bash
ln -s "$(pwd)/skill" ~/.claude/skills/fizzy-dash
```

The skill is independent of the [fizzy CLI skill](https://github.com/basecamp/fizzy-cli) (`~/.claude/skills/fizzy`). The fizzy skill manages boards/cards/comments directly via the fizzy CLI. This skill (fizzy-dash) syncs that data locally and generates dashboards and reports.

Since the skill is a symlink, any edits to `skill/SKILL.md` in the repo take effect immediately.

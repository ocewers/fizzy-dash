from pathlib import Path
import json
import os

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def get_account_from_env() -> str | None:
    return os.environ.get("FIZZY_ACCOUNT") or None


def list_synced_accounts() -> list[dict]:
    """Return list of {'id': str, 'name': str} for accounts with synced data."""
    if not DATA_DIR.exists():
        return []
    accounts = []
    for d in sorted(DATA_DIR.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        state_file = d / ".sync_state.json"
        name = ""
        if state_file.exists():
            state = json.loads(state_file.read_text(encoding="utf-8"))
            name = state.get("account_name", "")
        accounts.append({"id": d.name, "name": name})
    return accounts


def get_account_dir(account: str) -> Path:
    d = DATA_DIR / account
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_sync_state_path(account: str) -> Path:
    return get_account_dir(account) / ".sync_state.json"

import json
import subprocess
from typing import Any


class FizzyError(Exception):
    pass


def _run(args: list[str], account: str) -> dict[str, Any]:
    cmd = ["fizzy", *args, "--account", account]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise FizzyError(f"fizzy {' '.join(args)} failed: {result.stderr}")
    data = json.loads(result.stdout)
    if not data.get("success"):
        err = data.get("error", {}).get("message", "Unknown error")
        raise FizzyError(f"fizzy {' '.join(args)}: {err}")
    return data


def list_boards(account: str) -> list[dict]:
    return _run(["board", "list"], account)["data"]


def list_users(account: str) -> list[dict]:
    return _run(["user", "list"], account)["data"]


def list_tags(account: str) -> list[dict]:
    return _run(["tag", "list"], account)["data"]


def list_columns(account: str, board_id: str) -> list[dict]:
    return _run(["column", "list", "--board", board_id], account)["data"]


def list_cards(
    account: str, board_id: str, indexed_by: str | None = None
) -> list[dict]:
    args = ["card", "list", "--board", board_id, "--all"]
    if indexed_by:
        args.extend(["--indexed-by", indexed_by])
    return _run(args, account)["data"]


def show_card(account: str, card_number: int) -> dict:
    return _run(["card", "show", str(card_number)], account)["data"]


def list_comments(account: str, card_number: int) -> list[dict]:
    return _run(["comment", "list", "--card", str(card_number)], account)["data"]


def get_account_name(account: str) -> str:
    """Look up account name via fizzy identity show."""
    cmd = ["fizzy", "identity", "show"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return ""
    try:
        data = json.loads(result.stdout)
        for acct in data.get("data", {}).get("accounts", []):
            slug = acct.get("slug", "")
            if slug.strip("/") == account:
                return acct.get("name", "")
    except (json.JSONDecodeError, KeyError):
        pass
    return ""

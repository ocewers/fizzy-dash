from datetime import datetime, timezone

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from fizzy_dash import extractor
from fizzy_dash.models import Board, Card, Column, Comment, Step, Tag, User
from fizzy_dash.storage import (
    load_sync_state,
    read_entities,
    save_sync_state,
    write_entities,
)

console = Console()


def _parse_card(raw: dict) -> Card:
    assignees = raw.get("assignees") or []
    tags = raw.get("tags") or []
    board = raw.get("board", {})
    column = raw.get("column", {})
    creator = raw.get("creator", {})
    return Card(
        id=raw["id"],
        number=raw["number"],
        title=raw["title"],
        board_id=board.get("id", ""),
        board_name=board.get("name", ""),
        column_id=column.get("id", ""),
        column_name=column.get("name", ""),
        creator_id=creator.get("id", ""),
        creator_name=creator.get("name", ""),
        created_at=raw.get("created_at", ""),
        last_active_at=raw.get("last_active_at", ""),
        url=raw.get("url", ""),
        closed=raw.get("closed", False),
        postponed=raw.get("postponed", False),
        golden=raw.get("golden", False),
        status=raw.get("status", ""),
        description=raw.get("description", ""),
        assignee_ids=";".join(a["id"] for a in assignees),
        assignee_names=";".join(a["name"] for a in assignees),
        tag_ids=";".join(t["id"] for t in tags),
        tag_names=";".join(t.get("name", "") for t in tags),
        has_attachments=raw.get("has_attachments", False),
    )


def _parse_steps(raw_card: dict) -> list[Step]:
    steps = raw_card.get("steps") or []
    return [
        Step(
            id=s["id"],
            card_id=raw_card["id"],
            card_number=raw_card["number"],
            body=s.get("body", ""),
            completed=s.get("completed", False),
            position=s.get("position", 0),
            created_at=s.get("created_at", ""),
        )
        for s in steps
    ]


def _parse_comments(raw_comments: list[dict], card_id: str, card_number: int) -> list[Comment]:
    return [
        Comment(
            id=c["id"],
            card_id=card_id,
            card_number=card_number,
            creator_id=c.get("creator", {}).get("id", ""),
            creator_name=c.get("creator", {}).get("name", ""),
            body_plain_text=c.get("body", {}).get("plain_text", ""),
            created_at=c.get("created_at", ""),
            updated_at=c.get("updated_at", ""),
            url=c.get("url", ""),
        )
        for c in raw_comments
    ]


def _match_board(name_or_id: str, raw_boards: list[dict]) -> dict | None:
    """Match a board by name (case-insensitive) or ID."""
    for b in raw_boards:
        if b["id"] == name_or_id or b["name"].lower() == name_or_id.lower():
            return b
    return None


def sync_account(
    account: str,
    full: bool = False,
    exclude: list[str] | None = None,
    include: list[str] | None = None,
) -> dict[str, int]:
    state = {} if full else load_sync_state(account)
    card_hashes = state.get("card_hashes", {})
    excluded_boards: list[dict] = state.get("excluded_boards", [])
    counts: dict[str, int] = {}

    # --- Boards ---
    console.print("[bold]Syncing boards...[/bold]")
    raw_boards = extractor.list_boards(account)

    # Process --exclude flags: add to exclusion list
    for name_or_id in (exclude or []):
        match = _match_board(name_or_id, raw_boards)
        if match:
            if not any(e["id"] == match["id"] for e in excluded_boards):
                excluded_boards.append({"id": match["id"], "name": match["name"]})
                console.print(f"  [yellow]Excluded:[/yellow] {match['name']}")
        else:
            console.print(f"  [red]Board not found:[/red] {name_or_id}")

    # Process --include flags: remove from exclusion list
    for name_or_id in (include or []):
        match = _match_board(name_or_id, raw_boards)
        if match:
            before = len(excluded_boards)
            excluded_boards = [e for e in excluded_boards if e["id"] != match["id"]]
            if len(excluded_boards) < before:
                console.print(f"  [green]Included:[/green] {match['name']}")
            else:
                console.print(f"  [dim]{match['name']} was not excluded[/dim]")
        else:
            console.print(f"  [red]Board not found:[/red] {name_or_id}")

    # Filter out excluded boards
    excluded_ids = {e["id"] for e in excluded_boards}
    if excluded_ids:
        console.print(f"  [dim]Excluding {len(excluded_ids)} board(s): {', '.join(e['name'] for e in excluded_boards)}[/dim]")

    boards = [
        Board(
            id=b["id"],
            name=b["name"],
            created_at=b.get("created_at", ""),
            creator_id=b.get("creator", {}).get("id", ""),
            creator_name=b.get("creator", {}).get("name", ""),
            url=b.get("url", ""),
            all_access=b.get("all_access", False),
            auto_postpone_period_in_days=b.get("auto_postpone_period_in_days", 30),
        )
        for b in raw_boards
        if b["id"] not in excluded_ids
    ]
    counts["boards"] = write_entities(account, "boards", boards)
    console.print(f"  {counts['boards']} boards")

    # --- Users ---
    console.print("[bold]Syncing users...[/bold]")
    raw_users = extractor.list_users(account)
    users = [
        User(
            id=u["id"],
            name=u["name"],
            email_address=u.get("email_address") or "",
            role=u.get("role", ""),
            active=u.get("active", True),
            created_at=u.get("created_at", ""),
            url=u.get("url", ""),
        )
        for u in raw_users
    ]
    counts["users"] = write_entities(account, "users", users)
    console.print(f"  {counts['users']} users")

    # --- Tags ---
    console.print("[bold]Syncing tags...[/bold]")
    raw_tags = extractor.list_tags(account)
    tags = [
        Tag(
            id=t["id"],
            name=t["name"],
            color=t.get("color", ""),
        )
        for t in raw_tags
    ]
    counts["tags"] = write_entities(account, "tags", tags)
    console.print(f"  {counts['tags']} tags")

    # --- Columns (per board) ---
    console.print("[bold]Syncing columns...[/bold]")
    all_columns: list[Column] = []
    for board in boards:
        raw_cols = extractor.list_columns(account, board.id)
        for c in raw_cols:
            all_columns.append(
                Column(
                    id=c["id"],
                    name=c["name"],
                    board_id=board.id,
                    board_name=board.name,
                    kind=c.get("kind", ""),
                    pseudo=c.get("pseudo", False),
                    color_name=c.get("color", {}).get("name", "") if isinstance(c.get("color"), dict) else "",
                    created_at=c.get("created_at", ""),
                )
            )
    counts["columns"] = write_entities(account, "columns", all_columns)
    console.print(f"  {counts['columns']} columns")

    # --- Cards (open + closed per board) ---
    console.print("[bold]Syncing cards...[/bold]")
    all_raw_cards: list[dict] = []
    for board in boards:
        # Open cards (default)
        open_cards = extractor.list_cards(account, board.id)
        all_raw_cards.extend(open_cards)
        # Closed cards
        closed_cards = extractor.list_cards(account, board.id, indexed_by="closed")
        all_raw_cards.extend(closed_cards)

    all_cards = [_parse_card(c) for c in all_raw_cards]
    counts["cards"] = write_entities(account, "cards", all_cards)
    console.print(f"  {counts['cards']} cards")

    # --- Card details (steps + comments) - incremental ---
    console.print("[bold]Syncing card details (steps + comments)...[/bold]")

    # Load existing steps/comments for merge
    existing_steps = read_entities(account, "steps", Step)
    existing_comments = read_entities(account, "comments", Comment)
    steps_by_card: dict[str, list[Step]] = {}
    for s in existing_steps:
        steps_by_card.setdefault(s.card_id, []).append(s)
    comments_by_card: dict[str, list[Comment]] = {}
    for c in existing_comments:
        comments_by_card.setdefault(c.card_id, []).append(c)

    all_steps: list[Step] = []
    all_comments: list[Comment] = []
    fetched = 0
    skipped = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Fetching details...", total=len(all_cards))
        for card in all_cards:
            old_hash = card_hashes.get(card.id)
            new_hash = card.last_active_at

            if old_hash == new_hash and not full:
                # Use cached data
                all_steps.extend(steps_by_card.get(card.id, []))
                all_comments.extend(comments_by_card.get(card.id, []))
                skipped += 1
            else:
                # Fetch fresh
                try:
                    raw_detail = extractor.show_card(account, card.number)
                    all_steps.extend(_parse_steps(raw_detail))
                except Exception:
                    pass  # card detail may fail for some cards

                try:
                    raw_comments = extractor.list_comments(account, card.number)
                    all_comments.extend(
                        _parse_comments(raw_comments, card.id, card.number)
                    )
                except Exception:
                    pass

                card_hashes[card.id] = new_hash
                fetched += 1

            progress.advance(task)

    console.print(f"  {fetched} cards fetched, {skipped} skipped (cached)")

    counts["steps"] = write_entities(account, "steps", all_steps)
    counts["comments"] = write_entities(account, "comments", all_comments)
    console.print(f"  {counts['steps']} steps, {counts['comments']} comments")

    # Resolve account name
    account_name = state.get("account_name", "")
    if not account_name:
        account_name = extractor.get_account_name(account)

    # Save sync state
    save_sync_state(account, {
        "card_hashes": card_hashes,
        "excluded_boards": excluded_boards,
        "account_name": account_name,
        "last_sync": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
    })

    return counts

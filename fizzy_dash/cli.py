from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table

from fizzy_dash.config import get_account_from_env, list_synced_accounts
from fizzy_dash.storage import get_entity_counts, load_sync_state, ENTITY_FILES

app = typer.Typer(help="Fizzy data extraction & dashboard tool.")
console = Console()


def _format_account(acct: dict) -> str:
    if acct["name"]:
        return f"{acct['name']} ({acct['id']})"
    return acct["id"]


def _resolve_account(account: str | None) -> str:
    # Explicit --account flag
    if account:
        return account

    # Environment variable
    env = get_account_from_env()
    if env:
        return env

    # Auto-detect from data/
    accounts = list_synced_accounts()

    if len(accounts) == 1:
        acct = accounts[0]
        console.print(f"Using account [bold]{_format_account(acct)}[/bold]")
        return acct["id"]

    if len(accounts) > 1:
        console.print("[bold]Multiple accounts found:[/bold]\n")
        for i, acct in enumerate(accounts, 1):
            console.print(f"  [cyan]{i}[/cyan]  {_format_account(acct)}")
        console.print()

        choice = console.input("[bold]Select account[/bold] [dim](number)[/dim]: ")
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(accounts):
                return accounts[idx]["id"]
        except ValueError:
            # Maybe they typed the account ID directly
            for acct in accounts:
                if choice.strip() == acct["id"]:
                    return choice.strip()

        console.print("[red]Invalid selection.[/red]")
        raise typer.Exit(1)

    # No data, no env, no flag
    console.print("[red]No account specified and no synced data found.[/red]")
    console.print("Use [bold]--account <id>[/bold] or set [bold]FIZZY_ACCOUNT[/bold] env var.")
    console.print("Find your account ID with: [dim]fizzy identity show[/dim]")
    raise typer.Exit(1)


@app.command()
def sync(
    account: Annotated[Optional[str], typer.Option(help="Fizzy account ID")] = None,
    full: bool = typer.Option(False, help="Full sync, ignore cache"),
    exclude: Annotated[Optional[list[str]], typer.Option(help="Exclude board (name or ID). Persists across syncs.")] = None,
    include: Annotated[Optional[list[str]], typer.Option(help="Re-include a previously excluded board.")] = None,
):
    """Sync data from Fizzy to local CSV files."""
    acct = _resolve_account(account)
    from fizzy_dash.sync import sync_account

    console.print(f"[bold]Syncing account {acct}...[/bold]")
    counts = sync_account(acct, full=full, exclude=exclude, include=include)
    console.print(f"\n[green bold]Sync complete![/green bold]")
    for entity, count in counts.items():
        console.print(f"  {entity}: {count}")


@app.command()
def dashboard(
    account: Annotated[Optional[str], typer.Option(help="Fizzy account ID")] = None,
    no_open: bool = typer.Option(False, "--no-open", help="Don't open browser"),
):
    """Generate an HTML dashboard from synced data."""
    acct = _resolve_account(account)
    from fizzy_dash.dashboard import generate_dashboard

    path = generate_dashboard(acct, open_browser=not no_open)
    console.print(f"[green]Dashboard generated:[/green] {path}")


@app.command()
def export(
    entity: str = typer.Argument(help=f"Entity to export: {', '.join(ENTITY_FILES.keys())}"),
    account: Annotated[Optional[str], typer.Option(help="Fizzy account ID")] = None,
):
    """Export a specific entity CSV to stdout."""
    acct = _resolve_account(account)
    if entity not in ENTITY_FILES:
        console.print(f"[red]Unknown entity:[/red] {entity}")
        console.print(f"Available: {', '.join(ENTITY_FILES.keys())}")
        raise typer.Exit(1)

    from fizzy_dash.config import get_account_dir

    path = get_account_dir(acct) / f"{entity}.csv"
    if not path.exists():
        console.print(f"[red]No data for {entity}. Run sync first.[/red]")
        raise typer.Exit(1)
    print(path.read_text(encoding="utf-8"), end="")


@app.command()
def status(
    account: Annotated[Optional[str], typer.Option(help="Fizzy account ID")] = None,
):
    """Show sync status and data summary."""
    acct = _resolve_account(account)
    state = load_sync_state(acct)
    counts = get_entity_counts(acct)

    name = state.get("account_name", "")
    title = f"Fizzy Dash — {name} ({acct})" if name else f"Fizzy Dash — Account {acct}"

    table = Table(title=title)
    table.add_column("Entity", style="cyan")
    table.add_column("Records", justify="right", style="green")

    for entity, count in counts.items():
        table.add_row(entity, str(count))

    console.print(table)

    if state.get("last_sync"):
        console.print(f"\nLast sync: [bold]{state['last_sync']}[/bold]")
    else:
        console.print("\n[yellow]No sync has been performed yet.[/yellow]")

    excluded = state.get("excluded_boards", [])
    if excluded:
        names = ", ".join(e["name"] for e in excluded)
        console.print(f"Excluded boards: [yellow]{names}[/yellow]")

import json
import webbrowser
from pathlib import Path

import jinja2
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from fizzy_dash.config import get_account_dir, get_sync_state_path

TEMPLATE_DIR = Path(__file__).parent.parent / "templates"


def _read_csv(account: str, entity: str) -> pd.DataFrame:
    path = get_account_dir(account) / f"{entity}.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8")


def _fig_to_html(fig) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False)


_NOT_ASSIGNED = '<span class="not-assigned">Not assigned</span>'


def _assignee(val) -> str:
    if pd.isna(val) or str(val).strip() == "":
        return _NOT_ASSIGNED
    return str(val)


def _get_account_name(account: str) -> str:
    path = get_sync_state_path(account)
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        return state.get("account_name", "")
    return ""


def generate_dashboard(account: str, open_browser: bool = True) -> Path:
    cards = _read_csv(account, "cards")
    boards = _read_csv(account, "boards")
    steps = _read_csv(account, "steps")
    comments = _read_csv(account, "comments")
    columns = _read_csv(account, "columns")
    users = _read_csv(account, "users")
    tags = _read_csv(account, "tags")

    account_name = _get_account_name(account)
    now = pd.Timestamp.now(tz="UTC")

    sections: list[dict] = []

    # ── Parse dates once ──
    if not cards.empty:
        cards["_created"] = pd.to_datetime(cards["created_at"], errors="coerce", utc=True)
        cards["_active"] = pd.to_datetime(cards["last_active_at"], errors="coerce", utc=True)
        cards["_status"] = cards.apply(
            lambda r: "Closed" if r.get("closed") else ("Postponed" if r.get("postponed") else "Open"),
            axis=1,
        )
        cards["_age_days"] = (now - cards["_created"]).dt.days
        cards["_inactive_days"] = (now - cards["_active"]).dt.days

    if not comments.empty:
        comments["_created"] = pd.to_datetime(comments["created_at"], errors="coerce", utc=True)

    # ── Summary KPIs ──
    open_cards = cards[cards["_status"] == "Open"] if not cards.empty else pd.DataFrame()
    closed_cards_df = cards[cards["_status"] == "Closed"] if not cards.empty else pd.DataFrame()

    unassigned = open_cards[
        (open_cards["assignee_names"].isna()) | (open_cards["assignee_names"] == "")
    ] if not open_cards.empty else pd.DataFrame()

    golden = open_cards[open_cards["golden"] == True] if not open_cards.empty else pd.DataFrame()

    steps_completed = int(steps["completed"].sum()) if not steps.empty else 0
    steps_total = len(steps) if not steps.empty else 0

    summary = {
        "boards": len(boards),
        "open_cards": len(open_cards),
        "closed_cards": len(closed_cards_df),
        "postponed_cards": len(cards[cards["_status"] == "Postponed"]) if not cards.empty else 0,
        "total_cards": len(cards),
        "unassigned_cards": len(unassigned),
        "golden_cards": len(golden),
        "users": len(users),
        "comments": len(comments),
        "steps_completed": steps_completed,
        "steps_total": steps_total,
    }

    # ── 1. Board overview table ──
    if not cards.empty:
        board_stats = []
        for _, board in boards.iterrows():
            bc = cards[cards["board_id"] == board["id"]]
            board_stats.append({
                "name": board["name"],
                "open": int((bc["_status"] == "Open").sum()),
                "closed": int((bc["_status"] == "Closed").sum()),
                "postponed": int((bc["_status"] == "Postponed").sum()),
                "unassigned": int(
                    ((bc["_status"] == "Open") &
                     ((bc["assignee_names"].isna()) | (bc["assignee_names"] == ""))
                    ).sum()
                ),
                "avg_age": round(bc.loc[bc["_status"] == "Open", "_age_days"].mean(), 1)
                if (bc["_status"] == "Open").any() else 0,
            })
        sections.append({
            "id": "board-overview",
            "title": "Board overview",
            "type": "table",
            "headers": ["Board", "Open", "Closed", "Postponed", "Unassigned", "Avg age (days)"],
            "rows": [
                [s["name"], s["open"], s["closed"], s["postponed"], s["unassigned"],
                 s["avg_age"] if s["avg_age"] else "–"]
                for s in board_stats
            ],
        })

    # ── 2. Cards per board (stacked by status) ──
    if not cards.empty:
        board_status = cards.groupby(["board_name", "_status"]).size().reset_index(name="count")
        fig = px.bar(
            board_status, x="board_name", y="count", color="_status",
            title="Cards per board",
            color_discrete_map={"Open": "#4CAF50", "Closed": "#9E9E9E", "Postponed": "#FF9800"},
            labels={"board_name": "Board", "count": "Cards", "_status": "Status"},
        )
        fig.update_layout(barmode="stack", xaxis_tickangle=-45, margin=dict(b=120))
        sections.append({"id": "cards-per-board", "title": "Cards per board", "type": "chart", "html": _fig_to_html(fig)})

    # ── 3. Open cards per column (per board) ──
    if not open_cards.empty:
        open_with_col = open_cards[open_cards["column_name"].notna() & (open_cards["column_name"] != "")]
        if not open_with_col.empty:
            col_board = open_with_col.groupby(["board_name", "column_name"]).size().reset_index(name="count")
            fig = px.bar(
                col_board, x="count", y="column_name", color="board_name",
                orientation="h", title="Open cards per column",
                labels={"column_name": "Column", "count": "Cards", "board_name": "Board"},
            )
            fig.update_layout(barmode="stack", yaxis={"categoryorder": "total ascending"})
            sections.append({"id": "cards-per-column", "title": "Open cards per column", "type": "chart", "html": _fig_to_html(fig)})

    # ── 4. Throughput: created vs closed over time ──
    if not cards.empty:
        valid_created = cards.dropna(subset=["_created"])
        if not valid_created.empty:
            created_weekly = valid_created.set_index("_created").resample("W").size().reset_index(name="created")
            created_weekly.columns = ["week", "created"]

            # Closed cards — use last_active_at as approximate close date
            closed_valid = closed_cards_df.dropna(subset=["_active"])
            closed_weekly = pd.DataFrame(columns=["week", "closed"])
            if not closed_valid.empty:
                closed_weekly = closed_valid.set_index("_active").resample("W").size().reset_index(name="closed")
                closed_weekly.columns = ["week", "closed"]

            throughput = pd.merge(created_weekly, closed_weekly, on="week", how="outer").fillna(0)
            throughput = throughput.sort_values("week")

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=throughput["week"], y=throughput["created"],
                name="Created", mode="lines+markers", line=dict(color="#2196F3"),
            ))
            fig.add_trace(go.Scatter(
                x=throughput["week"], y=throughput["closed"],
                name="Closed", mode="lines+markers", line=dict(color="#4CAF50"),
            ))
            fig.update_layout(title="Throughput: created vs closed per week",
                              xaxis_title="Week", yaxis_title="Cards")
            sections.append({"id": "throughput", "title": "Throughput", "type": "chart", "html": _fig_to_html(fig)})

    # ── 5. Card age distribution (open cards) ──
    if not open_cards.empty:
        age_data = open_cards.dropna(subset=["_age_days"])
        if not age_data.empty:
            fig = px.histogram(
                age_data, x="_age_days", nbins=20,
                title="Age of open cards",
                labels={"_age_days": "Days since created", "count": "Cards"},
                color_discrete_sequence=["#7B1FA2"],
            )
            fig.update_layout(yaxis_title="Cards")
            sections.append({"id": "card-age", "title": "Card age distribution", "type": "chart", "html": _fig_to_html(fig)})

    # ── 6. Stale cards (open, no activity > 7 days) ──
    if not open_cards.empty:
        stale = open_cards[open_cards["_inactive_days"] > 7].sort_values("_inactive_days", ascending=False)
        if not stale.empty:
            rows = []
            for _, c in stale.head(20).iterrows():
                rows.append([
                    f"#{int(c['number'])}",
                    c["title"][:60] + ("..." if len(str(c["title"])) > 60 else ""),
                    c["board_name"],
                    c["column_name"] if pd.notna(c["column_name"]) else "–",
                    int(c["_inactive_days"]),
                    _assignee(c.get("assignee_names")),
                ])
            sections.append({
                "id": "stale-cards",
                "title": f"Stale cards ({len(stale)} cards without activity >7 days)",
                "type": "table",
                "headers": ["#", "Title", "Board", "Column", "Inactive days", "Assignee"],
                "rows": rows,
            })

    # ── 7. Unassigned open cards ──
    if not unassigned.empty:
        rows = []
        for _, c in unassigned.iterrows():
            rows.append([
                f"#{int(c['number'])}",
                c["title"][:60] + ("..." if len(str(c["title"])) > 60 else ""),
                c["board_name"],
                c["column_name"] if pd.notna(c["column_name"]) else "–",
                int(c["_age_days"]) if pd.notna(c["_age_days"]) else "–",
            ])
        sections.append({
            "id": "unassigned",
            "title": f"Unassigned open cards ({len(unassigned)})",
            "type": "table",
            "headers": ["#", "Title", "Board", "Column", "Age (days)"],
            "rows": rows,
        })

    # ── 8. Workload per person ──
    if not open_cards.empty:
        assigned = open_cards[open_cards["assignee_names"].notna() & (open_cards["assignee_names"] != "")]
        if not assigned.empty:
            names = assigned["assignee_names"].str.split(";").explode().str.strip()
            names = names[names != ""]
            if not names.empty:
                workload = names.value_counts().reset_index()
                workload.columns = ["person", "cards"]
                fig = px.bar(
                    workload, x="cards", y="person", orientation="h",
                    title="Workload per person (open cards)",
                    labels={"person": "Person", "cards": "Open cards"},
                    color_discrete_sequence=["#E91E63"],
                )
                sections.append({"id": "workload", "title": "Workload per person", "type": "chart", "html": _fig_to_html(fig)})

    # ── 9. Comment activity per person ──
    if not comments.empty:
        # Exclude system comments
        user_comments = comments[comments["creator_name"] != "System"]
        if not user_comments.empty:
            comment_counts = user_comments["creator_name"].value_counts().reset_index()
            comment_counts.columns = ["person", "comments"]
            fig = px.bar(
                comment_counts, x="comments", y="person", orientation="h",
                title="Comment activity per person",
                labels={"person": "Person", "comments": "Comments"},
                color_discrete_sequence=["#00897B"],
            )
            sections.append({"id": "comment-activity", "title": "Comment activity", "type": "chart", "html": _fig_to_html(fig)})

    # ── 10. Activity heatmap ──
    if not cards.empty:
        valid = cards.dropna(subset=["_active"])
        if not valid.empty:
            valid = valid.copy()
            valid["_weekday"] = valid["_active"].dt.day_name()
            valid["_hour"] = valid["_active"].dt.hour
            heatmap_data = valid.groupby(["_weekday", "_hour"]).size().reset_index(name="count")
            day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            heatmap_pivot = heatmap_data.pivot(index="_weekday", columns="_hour", values="count").fillna(0)
            heatmap_pivot = heatmap_pivot.reindex(day_order, fill_value=0)
            fig = px.imshow(
                heatmap_pivot, title="Activity heatmap",
                labels={"x": "Hour", "y": "Day", "color": "Activity"},
                color_continuous_scale="Blues", aspect="auto",
            )
            sections.append({"id": "heatmap", "title": "Activity heatmap", "type": "chart", "html": _fig_to_html(fig)})

    # ── 11. Step completion ──
    if not steps.empty:
        # Per-card step progress
        step_stats = steps.groupby("card_number").agg(
            total=("completed", "size"),
            done=("completed", "sum"),
        ).reset_index()
        step_stats["pct"] = (step_stats["done"] / step_stats["total"] * 100).round(0).astype(int)

        # Overall donut
        fig = go.Figure(data=[go.Pie(
            labels=["Completed", "Remaining"],
            values=[steps_completed, steps_total - steps_completed],
            marker_colors=["#4CAF50", "#FF5722"],
            hole=0.4,
        )])
        fig.update_layout(title=f"Step completion ({steps_completed}/{steps_total})")
        sections.append({"id": "steps", "title": "Step completion", "type": "chart", "html": _fig_to_html(fig)})

        # Per-card breakdown table
        if not cards.empty:
            rows = []
            for _, s in step_stats.iterrows():
                card_row = cards[cards["number"] == s["card_number"]]
                title = card_row.iloc[0]["title"] if not card_row.empty else f"Card #{int(s['card_number'])}"
                rows.append([
                    f"#{int(s['card_number'])}",
                    title[:50] + ("..." if len(str(title)) > 50 else ""),
                    f"{int(s['done'])}/{int(s['total'])}",
                    f"{s['pct']}%",
                ])
            sections.append({
                "id": "steps-per-card",
                "title": "Steps per card",
                "type": "table",
                "headers": ["#", "Card", "Steps", "Done"],
                "rows": rows,
            })

    # ── 12. Golden cards ──
    if not golden.empty:
        rows = []
        for _, c in golden.iterrows():
            rows.append([
                f"#{int(c['number'])}",
                c["title"][:60] + ("..." if len(str(c["title"])) > 60 else ""),
                c["board_name"],
                c["column_name"] if pd.notna(c["column_name"]) else "–",
                _assignee(c.get("assignee_names")),
            ])
        sections.append({
            "id": "golden",
            "title": f"Golden cards ({len(golden)})",
            "type": "table",
            "headers": ["#", "Title", "Board", "Column", "Assignee"],
            "rows": rows,
        })

    # ── 13. Tag distribution ──
    if not cards.empty:
        tagged = cards[cards["tag_names"].notna() & (cards["tag_names"] != "")]
        if not tagged.empty:
            tag_series = tagged["tag_names"].str.split(";").explode().str.strip()
            tag_series = tag_series[tag_series != ""]
            if not tag_series.empty:
                tag_counts = tag_series.value_counts().reset_index()
                tag_counts.columns = ["tag", "count"]
                fig = px.bar(
                    tag_counts, x="count", y="tag", orientation="h",
                    title="Tag distribution",
                    labels={"tag": "Tag", "count": "Cards"},
                    color_discrete_sequence=["#9C27B0"],
                )
                sections.append({"id": "tags", "title": "Tag distribution", "type": "chart", "html": _fig_to_html(fig)})

    # ── 14. Recently active cards ──
    if not open_cards.empty:
        recent = open_cards.sort_values("_active", ascending=False).head(10)
        rows = []
        for _, c in recent.iterrows():
            rows.append([
                f"#{int(c['number'])}",
                c["title"][:60] + ("..." if len(str(c["title"])) > 60 else ""),
                c["board_name"],
                c["column_name"] if pd.notna(c["column_name"]) else "–",
                _assignee(c.get("assignee_names")),
                c["_active"].strftime("%Y-%m-%d %H:%M") if pd.notna(c["_active"]) else "–",
            ])
        sections.append({
            "id": "recent",
            "title": "Recently active cards",
            "type": "table",
            "headers": ["#", "Title", "Board", "Column", "Assignee", "Last active"],
            "rows": rows,
        })

    # ── Render HTML ──
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=True,
    )
    template = env.get_template("dashboard.html")
    title = f"{account_name} ({account})" if account_name else f"Account {account}"
    html = template.render(
        title=title,
        summary=summary,
        sections=sections,
        generated_at=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
    )

    output_path = get_account_dir(account) / "dashboard.html"
    output_path.write_text(html, encoding="utf-8")

    if open_browser:
        webbrowser.open(f"file://{output_path.resolve()}")

    return output_path

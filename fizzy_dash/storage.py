import csv
import json
from dataclasses import asdict, fields
from pathlib import Path
from typing import TypeVar, Type

from fizzy_dash.config import get_account_dir, get_sync_state_path
from fizzy_dash.models import Board, Card, Column, Comment, Step, Tag, User

T = TypeVar("T")

ENTITY_FILES = {
    "boards": Board,
    "cards": Card,
    "columns": Column,
    "comments": Comment,
    "steps": Step,
    "tags": Tag,
    "users": User,
}


def _csv_path(account: str, entity: str) -> Path:
    return get_account_dir(account) / f"{entity}.csv"


def write_entities(account: str, entity: str, items: list) -> int:
    if not items:
        return 0
    path = _csv_path(account, entity)
    fieldnames = [f.name for f in fields(items[0])]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            writer.writerow(asdict(item))
    return len(items)


def read_entities(account: str, entity: str, cls: Type[T]) -> list[T]:
    path = _csv_path(account, entity)
    if not path.exists():
        return []
    result = []
    field_types = {f.name: f.type for f in fields(cls)}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            for key, val in row.items():
                ft = field_types.get(key, "str")
                if ft == "bool":
                    row[key] = val.lower() in ("true", "1", "yes")
                elif ft == "int":
                    row[key] = int(val) if val else 0
            result.append(cls(**row))
    return result


def load_sync_state(account: str) -> dict:
    path = get_sync_state_path(account)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_sync_state(account: str, state: dict) -> None:
    path = get_sync_state_path(account)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def get_entity_counts(account: str) -> dict[str, int]:
    counts = {}
    for entity in ENTITY_FILES:
        path = _csv_path(account, entity)
        if path.exists():
            with open(path, encoding="utf-8") as f:
                counts[entity] = sum(1 for _ in f) - 1  # minus header
        else:
            counts[entity] = 0
    return counts

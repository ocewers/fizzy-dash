from dataclasses import dataclass, field


@dataclass
class Board:
    id: str
    name: str
    created_at: str
    creator_id: str
    creator_name: str
    url: str
    all_access: bool = False
    auto_postpone_period_in_days: int = 30


@dataclass
class User:
    id: str
    name: str
    email_address: str
    role: str
    active: bool
    created_at: str
    url: str


@dataclass
class Tag:
    id: str
    name: str
    color: str = ""


@dataclass
class Column:
    id: str
    name: str
    board_id: str
    board_name: str
    kind: str = ""
    pseudo: bool = False
    color_name: str = ""
    created_at: str = ""


@dataclass
class Card:
    id: str
    number: int
    title: str
    board_id: str
    board_name: str
    column_id: str
    column_name: str
    creator_id: str
    creator_name: str
    created_at: str
    last_active_at: str
    url: str
    closed: bool = False
    postponed: bool = False
    golden: bool = False
    status: str = ""
    description: str = ""
    assignee_ids: str = ""  # semicolon-separated
    assignee_names: str = ""  # semicolon-separated
    tag_ids: str = ""  # semicolon-separated
    tag_names: str = ""  # semicolon-separated
    has_attachments: bool = False


@dataclass
class Step:
    id: str
    card_id: str
    card_number: int
    body: str
    completed: bool = False
    position: int = 0
    created_at: str = ""


@dataclass
class Comment:
    id: str
    card_id: str
    card_number: int
    creator_id: str
    creator_name: str
    body_plain_text: str
    created_at: str
    updated_at: str = ""
    url: str = ""

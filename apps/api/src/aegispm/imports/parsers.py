"""Format parsers for AegisPM CSV, Jira CSV exports, and Trello JSON boards."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from typing import Any

from aegispm.imports.schemas import ImportFormat


@dataclass(slots=True)
class RawImportRow:
    row_number: int
    external_ref: str | None
    title: str
    description_md: str
    raw_type: str | None
    raw_status: str | None
    raw_priority: str | None
    raw_assignee: str | None
    raw_story_points: str | None
    raw_due_date: str | None


def _norm_key(name: str) -> str:
    return name.strip().lstrip("\ufeff").lower()


def _pick(row: dict[str, str], *aliases: str) -> str:
    for alias in aliases:
        val = row.get(alias)
        if val is not None and val.strip() != "":
            return val.strip()
    return ""


def _parse_aegis_csv(content: str) -> list[RawImportRow]:
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    if not reader.fieldnames:
        return []
    rows: list[RawImportRow] = []
    for idx, raw in enumerate(reader, start=2):
        norm = {_norm_key(k): (v or "") for k, v in raw.items() if k is not None}
        if not any(v.strip() for v in norm.values()):
            continue
        rows.append(
            RawImportRow(
                row_number=idx,
                external_ref=_pick(norm, "external_ref", "external_id", "key", "id") or None,
                title=_pick(norm, "title", "summary", "name"),
                description_md=_pick(norm, "description", "description_md"),
                raw_type=_pick(norm, "type", "issue_type") or None,
                raw_status=_pick(norm, "status", "status_key") or None,
                raw_priority=_pick(norm, "priority") or None,
                raw_assignee=_pick(norm, "assignee", "assignee_email") or None,
                raw_story_points=_pick(norm, "story_points", "points", "estimate") or None,
                raw_due_date=_pick(norm, "due_date", "due") or None,
            )
        )
    return rows


def _parse_jira_csv(content: str) -> list[RawImportRow]:
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    if not reader.fieldnames:
        return []
    rows: list[RawImportRow] = []
    for idx, raw in enumerate(reader, start=2):
        norm = {_norm_key(k): (v or "") for k, v in raw.items() if k is not None}
        if not any(v.strip() for v in norm.values()):
            continue
        rows.append(
            RawImportRow(
                row_number=idx,
                external_ref=_pick(norm, "issue key", "issue id", "key", "external_ref") or None,
                title=_pick(norm, "summary", "title"),
                description_md=_pick(norm, "description"),
                raw_type=_pick(norm, "issue type", "type") or None,
                raw_status=_pick(norm, "status") or None,
                raw_priority=_pick(norm, "priority") or None,
                raw_assignee=_pick(norm, "assignee", "assignee email") or None,
                raw_story_points=_pick(
                    norm,
                    "custom field (story points)",
                    "story points",
                    "story_points",
                )
                or None,
                raw_due_date=_pick(norm, "due date", "due_date") or None,
            )
        )
    return rows


def _parse_trello_json(content: str) -> list[RawImportRow]:
    try:
        data: Any = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid Trello JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("Trello JSON root must be an object containing 'cards' and 'lists'.")

    lists_by_id: dict[str, str] = {}
    for lst in data.get("lists", []):
        if isinstance(lst, dict) and lst.get("id"):
            lists_by_id[str(lst["id"])] = str(lst.get("name") or "")

    cards = data.get("cards", [])
    if not isinstance(cards, list):
        raise ValueError("Trello JSON 'cards' field must be an array.")

    rows: list[RawImportRow] = []
    for idx, card in enumerate(cards, start=1):
        if not isinstance(card, dict):
            continue
        if card.get("closed") is True:
            continue
        list_name = lists_by_id.get(str(card.get("idList") or ""), "")
        due_raw = str(card.get("due") or "").strip()
        due_date_str = due_raw[:10] if len(due_raw) >= 10 else ""
        priority_raw: str | None = None
        for lbl in card.get("labels", []) if isinstance(card.get("labels"), list) else []:
            if isinstance(lbl, dict):
                lname = str(lbl.get("name") or "").strip().upper()
                if lname in {"URGENT", "HIGH", "MEDIUM", "LOW"}:
                    priority_raw = lname
                    break
        ext = str(card.get("id") or card.get("shortLink") or "").strip() or None
        rows.append(
            RawImportRow(
                row_number=idx,
                external_ref=ext,
                title=str(card.get("name") or "").strip(),
                description_md=str(card.get("desc") or "").strip(),
                raw_type=None,
                raw_status=list_name or None,
                raw_priority=priority_raw,
                raw_assignee=None,
                raw_story_points=None,
                raw_due_date=due_date_str or None,
            )
        )
    return rows


def parse_import_payload(fmt: ImportFormat, content: str) -> list[RawImportRow]:
    if fmt == "aegis-csv":
        return _parse_aegis_csv(content)
    if fmt == "jira-csv":
        return _parse_jira_csv(content)
    return _parse_trello_json(content)

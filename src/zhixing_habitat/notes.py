"""Opt-in Markdown import. Only explicit cards, never a vault crawler."""

import json

from .store import HabitatError, identifier


def unique_fields(items):
    record = {}
    for key, value in items:
        if key in record:
            raise HabitatError("duplicate JSON field")
        record[key] = value
    return record


def read_note(raw: bytes) -> list[dict]:
    """Read exactly one top-level JSON array inside a zhixing fenced block."""
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise HabitatError("source must be UTF-8 Markdown") from exc
    fence = chr(96) * 3
    marker = fence + "zhixing"
    if text.splitlines().count(marker) != 1:
        raise HabitatError("expected one zhixing block")
    lines = text.split("\n")
    begin = lines.index(marker) + 1
    try:
        end = lines.index(fence, begin)
        payload = json.loads("\n".join(lines[begin:end]), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError) as exc:
        raise HabitatError("invalid zhixing block") from exc
    if not isinstance(payload, list) or not 1 <= len(payload) <= 100:
        raise HabitatError("expected an array of 1..100 cards")
    allowed = {"key", "title", "body", "source", "kind", "tags", "expires"}
    seen = set()
    for card in payload:
        if (
            not isinstance(card, dict)
            or set(card) - allowed
            or not {"key", "title", "body", "source"} <= card.keys()
        ):
            raise HabitatError("unexpected or missing fields in note card")
        key = identifier(card["key"])
        if key in seen:
            raise HabitatError("duplicate key in note")
        seen.add(key)
    return payload

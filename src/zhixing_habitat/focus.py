"""Bounded, explicit title selection. No change to the evidence store or fitted rules."""

import hashlib
import json
import re
import unicodedata

from .catalog import _public
from .store import HabitatError, dump

PAGE = 8
NO_HISTORY = re.compile(
    r"(?:(?<![区识分辨鉴特级个差类判])别|勿|不要|不用|不必|不许|不准|不想|无需|不谈|不查|不看|不读|不参考|不使用|不加载|跳过|禁止)"
    r"(?!再?(?:忘|漏|忽略|跳过|丢掉))[^，。；！？,;!?\n]{0,14}(?:历史|记忆|知识库|wiki|旧资料|之前的对话|过往对话)"
    r"|(?:只|仅)(?:读|听|看|用|根据|参考|依据)(?:我发的|我)?(?:本条|这条|本次|这次|当前|本轮)的?(?:信息|消息|内容|输入|资料|问题)"
    r"|\b(?:do\s+not|don['’]?t|never|without|skip)\s+(?:(?:use|read|load|consult|the|prior|any|my|local|past|project|using)\s+){0,5}(?:wiki|memor(?:y|ies)|history|chats?)\b",
    re.I,
)


def opted_out(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()

    def refuses(value):
        # Strip the affirmative phrase only. A separate refusal still wins.
        value = re.sub(
            r"(?:不要|不用|别|勿|不能|不可|无需|不要再|禁止)(?:再|又)?(?:跳过|忽略|忘记|漏掉|丢掉)",
            "",
            value,
        )
        value = re.sub(r"\b(?:do\s+not|don['’]t|never)\s+(?:skip|ignore|forget)\b", "", value)
        return NO_HISTORY.search(value)

    return bool(refuses(normalized) or refuses(re.sub(r"\s+", "", normalized)))


def select(identity, epoch, cards, query, budget):
    """Resolve a card through its project+epoch+revision reference or fail closed."""
    visible = [r for r in cards.values() if r["kind"] != "guide"]

    def ref(r):
        marker = dump([identity, epoch, r["key"], r["rev"], "zhx-title-v1"])
        return "@read:" + hashlib.sha256(marker.encode()).hexdigest()[:20]

    def cursor(kind, position):
        marker = dump([identity, epoch, kind, position, "zhx-page-v1"])
        checksum = hashlib.sha256(marker.encode()).hexdigest()[:20]
        return f"@{kind}:{position}:{checksum}"

    def page_offset(kind):
        if query == f"@{kind}":
            return 0
        parts = query.split(":")
        if len(parts) == 3 and re.fullmatch(r"[1-9][0-9]{0,8}", parts[1]):
            position = int(parts[1])
            if query == cursor(kind, position):
                return position - 1
        raise HabitatError(f"invalid or changed page, refresh @{kind}")

    brief = query.startswith("@brief")
    if brief:
        cautions = [r for r in visible if r["kind"] == "caution"]
        offset = page_offset("brief")
        if offset >= len(cautions) and offset:
            raise HabitatError("invalid brief offset")
        values = []
        for row in cautions[offset : offset + PAGE]:
            item = _public(row)
            if len(dump([*values, item])) > budget:
                if not values:
                    raise HabitatError(
                        "caution exceeds budget, increase budget or check the source"
                    )
                break
            values.append(item)
        following = offset + len(values)
        return {
            "mode": "brief",
            "cards": values,
            "characters": len(dump(values)),
            "omitted": len(cautions) - following,
            "next": cursor("brief", following + 1) if following < len(cautions) else None,
        }
    page = query.startswith("@topics")
    if page:
        offset = page_offset("topics")
        if offset >= len(visible) and offset:
            raise HabitatError("invalid topic offset")
        topics = []
        for row in visible[offset : offset + PAGE]:
            label = {"ref": ref(row), "title": row["title"].replace("\n", " ")}
            hints = [v for v in json.loads(row["tags"]) if len(v) <= 16 and v.isprintable()][:2]
            if hints:
                label["tags"] = hints
            if len(dump([*topics, label])) > budget:
                if not topics:
                    raise HabitatError("title exceeds budget")
                break
            topics.append(label)
        following = offset + len(topics)
        return {
            "mode": "titles",
            "topics": topics,
            "cards": [],
            "characters": len(dump(topics)),
            "next": cursor("topics", following + 1) if following < len(visible) else None,
        }
    if not re.fullmatch(r"@read:[a-f0-9]{20}", query):
        raise HabitatError("expected @topics or a current @read reference")
    matches = [row for row in visible if ref(row) == query]
    if len(matches) != 1:
        raise HabitatError("unknown or changed topic, refresh @topics")
    values = [_public(matches[0])]
    if len(dump(values)) > budget:
        return {"mode": "selected", "cards": [], "omitted": 1, "characters": 2}
    return {"mode": "selected", "cards": values, "characters": len(dump(values))}

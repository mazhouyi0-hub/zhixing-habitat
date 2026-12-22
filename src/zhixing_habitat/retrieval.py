"""Small, language-aware lexical retriever with sparse, testable deltas."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import blake2b

from .catalog import _public
from .store import dump

_LATIN = re.compile(r"[^\W_]+")
_EAST = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff]+")
_STOP = frozenset(
    "the an to or and is of a this it are how can you do i for on in from use at where what my with please me 这个 如何 我们 请问 怎么".split()
)


def words(value: str) -> set[str]:
    """ASCII words and adjacent Han/kana bigrams. No language services."""
    text = unicodedata.normalize("NFKC", value).casefold()
    found = set()
    for run in _EAST.findall(text):
        found.update(run[i : i + 2] for i in range(len(run) - 1))
    found.update(w for w in _LATIN.findall(_EAST.sub(" ", text)) if len(w) >= 2)
    return found - _STOP


@dataclass(frozen=True)
class Sample:
    seq: int
    name: str
    split: str
    features: frozenset[str]
    want: frozenset[str]

    @classmethod
    def load(cls, row):
        return cls(
            row["seq"],
            row["name"],
            row["split"],
            frozenset(json.loads(row["features"])),
            frozenset(json.loads(row["wanted"])),
        )


class Index:
    """Feature hashes minimize stored data. They are not encryption."""

    def __init__(self, cards: dict, salt: bytes):
        # Experimental guide text may only leave through a registered track.
        self.cards = {k: v for k, v in cards.items() if v["kind"] != "guide"}
        self.salt = salt
        self.strong = {}
        self.weak = {}
        self.sizes = {}
        self.postings = defaultdict(set)
        for key, card in self.cards.items():
            self.strong[key] = self.features(" ".join([card["title"], *json.loads(card["tags"])]))
            self.weak[key] = self.features(card["body"]) - self.strong[key]
            self.sizes[key] = len(dump(_public(card)))
            for term in self.strong[key] | self.weak[key]:
                self.postings[term].add(key)

    def features(self, query: str) -> frozenset[str]:
        return features(query, self.salt)

    def rank(self, features, rules=(), *, limit=3, budget=900) -> tuple[list[str], int]:
        boost, suppress = set(), set()
        matches = set()
        for term in features:
            matches.update(self.postings.get(term, ()))
        for rule in rules:
            if rule["term"] in features:
                boost.update(rule["add"])
                suppress.update(rule["hide"])
        ranked = []
        for key in matches | boost:
            if key in suppress and key not in boost and self.cards[key]["kind"] != "caution":
                continue
            strong = len(features & self.strong[key])
            weak = len(features & self.weak[key])
            if key not in boost and not strong and weak < min(2, len(features)):
                continue
            score = 6 * strong + weak
            ranked.append((self.cards[key]["kind"] != "caution", key not in boost, -score, key))
        used, keys, omitted = 2, [], 0
        for *_, key in sorted(ranked):
            size = self.sizes[key] + bool(keys)
            if len(keys) >= limit or used + size > budget:
                omitted += 1
            else:
                keys.append(key)
                used += size
        return keys, omitted

    def predict(self, sample: Sample, rules) -> frozenset[str]:
        return frozenset(self.rank(sample.features, rules)[0])


def features(query: str, salt: bytes) -> frozenset[str]:
    return frozenset(
        blake2b(w.encode(), key=salt, digest_size=16).hexdigest() for w in words(query)
    )


def compare(before, after, wanted):
    """One lost correct result or one new false hit vetoes an improvement."""
    if (before & wanted) - after or (after - wanted) - before:
        return "regression"
    if before != wanted and after == wanted:
        return "gain"
    if not wanted and not before and not after:
        return "abstain"
    return "unchanged" if before == after else "partial"


def propose(index: Index, teaching: list[Sample], current: list[dict], attempted: set[str]):
    """Fit ONE new trigger on training evidence only. Never inspect holdouts here."""
    by_term = defaultdict(list)
    used = {r["term"] for r in current}
    old = {}
    for sample in teaching:
        old[sample.seq] = index.predict(sample, current)
        for term in sample.features - used:
            by_term[term].append(sample)
    candidates = []
    for term, cases in by_term.items():
        if len(cases) < 2 or len({s.want for s in cases}) != 1:
            continue
        want = cases[0].want
        errors = Counter(k for s in cases for k in old[s.seq] - want)
        # Do not erase a card simply by learning to hide it under its own name.
        hide = sorted(
            k
            for k in errors
            if errors[k] >= 2
            and index.cards[k]["kind"] != "caution"
            and term not in index.strong[k]
        )
        # Adding an already correctly ranked card can degrade unrelated queries.
        add = sorted(k for k in want if sum(k not in old[s.seq] for s in cases) >= 2)
        if not add and not hide:
            continue
        delta = {"term": term, "add": add, "hide": hide}
        if dump(delta) in attempted:
            continue
        changes = [compare(old[s.seq], index.predict(s, current + [delta]), s.want) for s in cases]
        if "regression" in changes or changes.count("gain") < 2:
            continue
        candidates.append((-changes.count("gain"), len(add) + len(hide), term, delta))
    return min(candidates)[3] if candidates else None


def evaluate(index: Index, samples: list[Sample], current: list[dict], delta: dict, cutoff: int):
    """Only outcomes arriving after the candidate froze can qualify it."""
    losses, gains, controls = [], [], []
    total = fresh = before_ok = after_ok = 0
    for sample in samples:
        a = index.predict(sample, current)
        b = index.predict(sample, current + [delta])
        total += 1
        before_ok += a == sample.want
        after_ok += b == sample.want
        change = compare(a, b, sample.want)
        if change == "regression":
            losses.append(sample.name)
        if sample.seq > cutoff and sample.split == "check":
            fresh += 1
            if change == "gain":
                gains.append(sample.name)
            elif change == "abstain":
                controls.append(sample.name)
    decision = "hold"
    if losses:
        decision = "reject"
    elif len(gains) >= 2 and controls:
        decision = "promote"
    return {
        "decision": decision,
        "checked": total,
        "fresh": fresh,
        "fresh_gains": gains,
        "negative_controls": controls,
        "regressions": losses,
        "before_exact": before_ok,
        "after_exact": after_ok,
    }

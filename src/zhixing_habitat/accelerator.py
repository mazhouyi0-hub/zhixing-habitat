"""Local shadow traffic. No model calls, test hand-labels or background job.

Both plans share eligibility checks and ranking. One rebuilds token postings for
each request. The other reads a compact inverted index and materializes only the
requested columns. Only the plan for computing lexical matches changes.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import statistics
import sys
import time
import unicodedata
from collections import defaultdict

from .retrieval import Index, features
from .store import dump

ABI = f"lex-1-{sys.version_info.major}.{sys.version_info.minor}-{unicodedata.unidata_version}"
# On small projects the SQLite calibration writes cost more than tokenization.
MIN_CARDS = 24
TRIALS = 5
RECHECK = 16
MAX_BYTES = 8_000_000


def _pack(index):
    terms = defaultdict(lambda: [[], []])
    for k in index.cards:
        for t in index.strong[k]:
            terms[t][0].append(k)
        for t in index.weak[k]:
            terms[t][1].append(k)
    return dump([index.sizes, terms]).encode()


class _Compiled(Index):
    def __init__(self, cards, salt, payload, terms):
        self.salt = salt
        self.cards = {k: v for k, v in cards.items() if v["kind"] != "guide"}
        self.sizes, data = json.loads(payload)
        if self.sizes.keys() != self.cards.keys():
            raise ValueError("incomplete index")
        self.postings = defaultdict(set)
        self.strong, self.weak = defaultdict(set), defaultdict(set)
        for t in terms:
            if t in data:
                high, low = data[t]
                for key in high:
                    self.strong[key].add(t)
                for key in low:
                    self.weak[key].add(t)
                self.postings[t].update(high, low)


def _measure(fn):
    start = time.perf_counter_ns()
    value = fn()
    return value, max(1, time.perf_counter_ns() - start)


def _qualify(probes):
    """Require a real hit, four wins and a 20% median reduction."""
    ratios = [p["compiled_ns"] / p["plain_ns"] for p in probes]
    return (
        any(p["hits"] for p in probes)
        and sum(r < 1 for r in ratios) >= 4
        and statistics.median(ratios) <= 0.8
        and sum(p["compiled_ns"] for p in probes) < sum(p["plain_ns"] for p in probes)
    )


def _info(db, s):
    row = db.execute(
        "SELECT stats FROM accelerator WHERE epoch=? AND head=? AND abi=?",
        (s["epoch"], s["head"], ABI),
    ).fetchone()
    return json.loads(row["stats"]) if row else None


def diagnostics(db, s, cards):
    state = _info(db, s)
    if not state:
        n = sum(c["kind"] != "guide" for c in cards.values())
        state = {
            "state": ("off" if not s["automatic"] else "small" if n < MIN_CARDS else "cold"),
            "probes": [],
        }
    state["probes"] = [{k: v for k, v in p.items() if k != "id"} for p in state["probes"]]
    return state


def park(store, s, reason, stats=None):
    stats = stats or _info(store.db, s) or {"probes": []}
    stats.update(state="parked", reason=reason)
    # No cached content is required to remember a rejection.
    store.db.execute(
        "INSERT OR REPLACE INTO accelerator VALUES(1,?,?,?,?,?,?)",
        (s["epoch"], s["head"], ABI, b"", "", dump(stats)),
    )
    store._record("engine_park", reason=reason, policy=s["head"])
    return stats


def select(store, s, cards, query, rules, limit, budget):
    terms = features(query, s["salt"])

    def rank(index):
        return index.rank(terms, rules, limit=limit, budget=budget)

    def plain():
        return rank(Index(cards, s["salt"]))

    if (
        not s["automatic"]
        or not terms
        or (limit, budget) != (3, 900)
        or sum(v["kind"] != "guide" for v in cards.values()) < MIN_CARDS
    ):
        return plain(), "plain"
    db = store.db
    stats = _info(db, s)
    if stats and stats["state"] == "parked":
        return plain(), "plain"
    if stats is None:
        data, setup = _measure(lambda: _pack(Index(cards, s["salt"])))
        if len(data) > MAX_BYTES:
            park(store, s, "index_size")
            return plain(), "plain"
        stats = {
            "state": "shadow",
            "setup_ns": setup,
            "bytes": len(data),
            "probes": [],
            "rechecks": 0,
            "slow_streak": 0,
        }
        db.execute(
            "INSERT OR REPLACE INTO accelerator VALUES(1,?,?,?,?,?,?)",
            (s["epoch"], s["head"], ABI, data, hashlib.sha256(data).hexdigest(), dump(stats)),
        )

    def compiled():
        row = db.execute("SELECT payload,digest FROM accelerator WHERE singleton=1").fetchone()
        if not row or hashlib.sha256(row["payload"]).hexdigest() != row["digest"]:
            raise ValueError("index integrity error")
        return rank(_Compiled(cards, s["salt"], row["payload"], terms))

    def persist():
        db.execute("UPDATE accelerator SET stats=? WHERE singleton=1", (dump(stats),))

    live = stats["state"] == "active"
    probe = hashlib.sha256(dump(sorted(terms)).encode()).hexdigest()
    if not live and any(p["id"] == probe for p in stats["probes"]):
        return plain(), "plain"
    # Keep committed stats in SQLite for the next CLI invocation. No transcript
    # or raw query is needed to measure distinct calibration inputs.
    try:
        if live:
            # An ordinary hot lookup must not fsync a counter. Stagger the first
            # audit across short-lived clients, then recheck every RECHECK calls.
            if not hasattr(store, "_countdown"):
                store._countdown = secrets.randbelow(RECHECK) + 1
            store._countdown -= 1
            if store._countdown > 0:
                return compiled(), "compiled"
            store._countdown = RECHECK
        if (len(stats["probes"]) + stats["rechecks"]) % 2:
            fast, cost = _measure(compiled)
            reference, normal = _measure(plain)
        else:
            reference, normal = _measure(plain)
            fast, cost = _measure(compiled)
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
        park(store, s, "index_invalid")
        return plain(), "plain"
    if fast != reference:
        park(store, s, "result_mismatch")
        return reference, "plain"
    if live:
        stats["rechecks"] += 1
        stats["slow_streak"] = stats["slow_streak"] + 1 if cost >= normal else 0
        if stats["slow_streak"] >= 3:
            park(store, s, "slow_rechecks", stats)
            return reference, "plain"
    else:
        stats["probes"].append(
            {"id": probe, "plain_ns": normal, "compiled_ns": cost, "hits": len(reference[0])}
        )
        if len(stats["probes"]) == TRIALS:
            if _qualify(stats["probes"]):
                stats["state"] = "active"
                store._record("engine_activate", policy=s["head"], probes=TRIALS)
            else:
                persist()
                park(store, s, "insufficient_gain")
                return reference, "plain"
    persist()
    return reference, "shadow"

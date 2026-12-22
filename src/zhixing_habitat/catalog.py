"""Trusted, versioned knowledge. Everything in the inbox is untrusted."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime

from .notes import read_note
from .store import (
    HabitatError,
    Store,
    dump,
    fingerprint,
    identifier,
    now,
    number,
    source_bytes,
    source_digest,
    string,
)

KINDS = ("fact", "method", "tool", "caution", "guide")


def _today():
    return datetime.now(UTC).date().isoformat()


def _public(row):
    return {k: row[k] for k in ("key", "rev", "kind", "title", "body", "source")}


class Catalog(Store):
    def _inventory(self):
        rows = self.db.execute(
            """SELECT c.* FROM cards c JOIN
            (SELECT key,MAX(rev) rev FROM cards GROUP BY key) latest USING(key,rev)
            ORDER BY key"""
        )
        active, missing, files = {}, {}, {}
        today = _today()
        for row in rows:
            key, watch = row["key"], row["watch"]
            if row["retired"]:
                missing[key] = "retired"
                continue
            if row["expires"] and row["expires"] <= today:
                missing[key] = "expired"
                continue
            if watch:
                if watch not in files:
                    try:
                        files[watch] = source_digest(self.root, watch)
                    except (OSError, HabitatError, RuntimeError):
                        files[watch] = None
                if not files[watch] or files[watch] != row["digest"]:
                    missing[key] = "source_changed"
                    continue
            active[key] = dict(row)
        return active, missing

    def _scope(self):
        """Revalidate sources *at use*, including after a long-lived client reconnects."""
        cards, excluded = self._inventory()
        s = self._settings()
        fp = fingerprint(s["profile"], cards)
        if fp != s["fingerprint"]:
            self.db.execute("DELETE FROM accelerator")
            self.db.execute("UPDATE settings SET epoch=epoch+1,head=0,fingerprint=?", (fp,))
            self._record(
                "reset",
                previous_epoch=s["epoch"],
                previous_policy=s["head"],
                active_cards=len(cards),
                excluded=len(excluded),
            )
            s = self._settings()
        return s, cards, excluded

    def _put(
        self,
        key,
        title,
        body,
        *,
        source,
        kind="fact",
        tags=None,
        expires=None,
        watch=None,
        if_rev=None,
    ):
        identifier(key, "card key")
        title = string(title, "title", 100)
        body = string(body, "body", 1500)
        source = string(source, "source label", 120)
        if kind not in KINDS:
            raise HabitatError("kind must be fact, method, tool, caution or guide")
        if tags is None:
            tags = []
        if not isinstance(tags, list) or len(tags) > 20:
            raise HabitatError("tags must be a list of up to 20 strings")
        tags = dump(sorted({string(t, "tag", 60) for t in tags}))
        if expires is not None:
            try:
                if date.fromisoformat(expires).isoformat() != expires or expires <= _today():
                    raise ValueError
            except (ValueError, TypeError) as e:
                raise HabitatError("expires must be a future UTC date YYYY-MM-DD") from e
        digest = None
        if watch is not None:
            try:
                digest = source_digest(self.root, watch)
            except (OSError, RuntimeError) as e:
                raise HabitatError("cannot read the selected local source") from e
        old = self.db.execute(
            "SELECT * FROM cards WHERE key=? ORDER BY rev DESC LIMIT 1", (key,)
        ).fetchone()
        fields = (kind, title, body, tags, source, expires, watch, digest, 0)
        if if_rev is not None:
            number(if_rev, "if_rev", 0, 2**31 - 1)
        if old and tuple(old)[2:] == fields and if_rev in (None, old["rev"]):
            return {"key": key, "rev": old["rev"], "changed": False}
        if (old and old["rev"] != if_rev) or (not old and if_rev not in (0, None)):
            raise HabitatError("card version conflict, check cards and supply if_rev")
        rev = old["rev"] + 1 if old else 1
        self.db.execute("INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?,?,?)", (key, rev, *fields))
        self._record("put", key=key, rev=rev)
        return {"key": key, "rev": rev, "changed": True}

    def put(
        self,
        key,
        title,
        body,
        *,
        source,
        kind="fact",
        tags=None,
        expires=None,
        watch=None,
        if_rev=None,
    ):
        with self._transaction():
            result = self._put(
                key,
                title,
                body,
                source=source,
                kind=kind,
                tags=tags,
                expires=expires,
                watch=watch,
                if_rev=if_rev,
            )
            result["epoch"] = self._scope()[0]["epoch"]
            return result

    def load(self, records: list[dict]):
        """Import an explicit card selection atomically. Never scan the workspace."""
        if not isinstance(records, list) or not 1 <= len(records) <= 500:
            raise HabitatError("a batch must contain 1..500 cards")
        with self._transaction():
            out, seen = [], set()
            for record in records:
                if not isinstance(record, dict):
                    raise HabitatError("card must be an object")
                key = identifier(record.get("key"), "card key")
                if key in seen:
                    raise HabitatError("duplicate key in batch")
                seen.add(key)
                try:
                    out.append(self._put(**record))
                except TypeError as exc:
                    raise HabitatError("unexpected or missing card fields") from exc
            return {"cards": out, "epoch": self._scope()[0]["epoch"]}

    def sync_note(self, path: str):
        """An explicit operator sync. Other text in the file never becomes a card."""
        if not isinstance(path, str) or not path.lower().endswith(".md"):
            raise HabitatError("select a project-relative .md source")
        with self._transaction():
            raw = source_bytes(self.root, path)
            expected = hashlib.sha256(raw).hexdigest()
            results = []
            for item in read_note(raw):
                old = self.db.execute(
                    "SELECT * FROM cards WHERE key=? ORDER BY rev DESC LIMIT 1", (item["key"],)
                ).fetchone()
                if old and (old["watch"] != path or old["retired"]):
                    raise HabitatError("note cannot take over an unrelated or retired key")
                rev = old["rev"] if old else 0
                results.append(self._put(**item, watch=path, if_rev=rev))
                if (
                    self.db.execute(
                        "SELECT digest FROM cards WHERE key=? ORDER BY rev DESC LIMIT 1",
                        (item["key"],),
                    ).fetchone()[0]
                    != expected
                ):
                    raise HabitatError("source changed during sync")
            if source_digest(self.root, path) != expected:
                raise HabitatError("source changed during sync")
            return {"cards": results, "epoch": self._scope()[0]["epoch"]}

    def retire(self, key: str, *, if_rev: int):
        identifier(key)
        number(if_rev, "if_rev", 1, 2**31 - 1)
        with self._transaction():
            row = self.db.execute(
                "SELECT * FROM cards WHERE key=? ORDER BY rev DESC LIMIT 1", (key,)
            ).fetchone()
            if not row or row["rev"] != if_rev or row["retired"]:
                raise HabitatError("no matching current revision to retire")
            rev = if_rev + 1
            self.db.execute(
                "INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (key, rev, row["kind"], row["title"], "", "[]", row["source"], None, None, None, 1),
            )
            self._record("retire", key=key, rev=rev)
            return {"key": key, "rev": rev, "epoch": self._scope()[0]["epoch"]}

    def cards(self):
        with self._transaction():
            s, active, excluded = self._scope()
            rows = self.db.execute(
                """SELECT c.* FROM cards c JOIN
                (SELECT key,MAX(rev) rev FROM cards GROUP BY key) latest USING(key,rev)
                ORDER BY key"""
            )
            return {
                "epoch": s["epoch"],
                "cards": [
                    {
                        "key": r["key"],
                        "rev": r["rev"],
                        "kind": r["kind"],
                        "title": r["title"],
                        "expires": r["expires"],
                        "state": "live" if r["key"] in active else excluded[r["key"]],
                    }
                    for r in rows
                ],
            }

    def profile(self, name: str):
        identifier(name, "profile")
        with self._transaction():
            old = self._settings()["profile"]
            if old != name:
                self.db.execute("UPDATE settings SET profile=?", (name,))
                self._record("profile", previous=old, current=name)
            return {"profile": name, "epoch": self._scope()[0]["epoch"]}

    def feedback(self, note: str) -> dict:
        note = string(note, "note", 500)
        with self._transaction():
            if (
                self.db.execute("SELECT count(*) FROM inbox WHERE state='pending'").fetchone()[0]
                >= 200
            ):
                raise HabitatError("feedback inbox full")
            existing = self.db.execute(
                "SELECT id FROM inbox WHERE note=? AND state='pending'", (note,)
            ).fetchone()
            if existing:
                return {"id": existing["id"], "status": "pending"}
            cursor = self.db.execute(
                "INSERT INTO inbox(created,note,state) VALUES(?,?,'pending')", (now(), note)
            )
            return {"id": cursor.lastrowid, "status": "pending"}

    def inbox(self):
        return {
            "untrusted": True,
            "items": [
                dict(row)
                for row in self.db.execute(
                    "SELECT id,created,note FROM inbox WHERE state='pending' ORDER BY id"
                )
            ],
        }

    def dismiss(self, item: int):
        number(item, "item", 1, 2**63 - 1)
        with self._transaction():
            n = self.db.execute(
                "UPDATE inbox SET state='dismissed', note='' WHERE id=? AND state='pending'",
                (item,),
            ).rowcount
            if not n:
                raise HabitatError("unknown pending note")
            self._record("dismiss", item=item)
            return {"id": item, "status": "dismissed"}

"""Local recommendations. A method is a card, never a command."""

from __future__ import annotations

import json

from . import accelerator
from .catalog import _public
from .learning import Learning
from .paired import judge, validate_pair
from .store import HabitatError, dump, identifier, number


class Habitat(Learning):
    def engine(self, pause=False):
        with self._transaction():
            s, cards, _ = self._scope()
            if pause:
                accelerator.park(self, s, "operator")
            return accelerator.diagnostics(self.db, s, cards)

    def status(self):
        with self._transaction():
            s, cards, excluded = self._scope()
            epoch = s["epoch"]
            pending = self.db.execute(
                "SELECT id,state FROM policies WHERE epoch=? AND state IN ('ready','frozen') ORDER BY state DESC,id",
                (epoch,),
            ).fetchall()
            tracks = dict(self.db.execute("SELECT name,state FROM tracks WHERE epoch=?", (epoch,)))
            counts = dict(
                self.db.execute(
                    "SELECT split,count(*) FROM samples WHERE epoch=? GROUP BY split", (epoch,)
                )
            )
            return {
                "identity": self.identity,
                "profile": s["profile"],
                "automatic": bool(s["automatic"]),
                "epoch": epoch,
                "live": len(cards),
                "excluded": excluded,
                "policy": s["head"],
                "candidate": dict(pending[0]) if pending else None,
                "pending_policies": [dict(r) for r in pending],
                "engine": accelerator.diagnostics(self.db, s, cards)["state"],
                "samples": {k: counts.get(k, 0) for k in ("teach", "check")},
                "tracks": tracks,
                "pending_feedback": self.db.execute(
                    "SELECT count(*) FROM inbox WHERE state='pending'"
                ).fetchone()[0],
            }

    def track(
        self, name: str, *, baseline: str, candidate: str, checks: list[str], metric="tokens"
    ):
        identifier(name, "track")
        identifier(baseline, "baseline")
        identifier(candidate, "candidate")
        if baseline == candidate:
            raise HabitatError("register two different methods")
        try:
            judge([], checks, metric)
        except ValueError as exc:
            raise HabitatError(str(exc)) from exc
        with self._transaction():
            s, cards, _ = self._scope()
            for k in (baseline, candidate):
                if k not in cards or cards[k]["kind"] != "guide":
                    raise HabitatError("both methods must be live guide cards")
            if self.db.execute(
                "SELECT 1 FROM tracks WHERE epoch=? AND name=?", (s["epoch"], name)
            ).fetchone():
                raise HabitatError("track already registered in this epoch")
            self.db.execute(
                "INSERT INTO tracks VALUES(?,?,?,?,?,?,'collect')",
                (s["epoch"], name, baseline, candidate, dump(sorted(checks)), metric),
            )
            self._record(
                "track",
                track=name,
                baseline=baseline,
                candidate=candidate,
                checks=checks,
                metric=metric,
            )
            return {"epoch": s["epoch"], "track": name, "state": "collect"}

    def _track(self, name, epoch):
        identifier(name, "track")
        row = self.db.execute(
            "SELECT * FROM tracks WHERE name=? AND epoch=?", (name, epoch)
        ).fetchone()
        if not row:
            raise HabitatError("unknown track in the current epoch")
        return row

    def _score(self, row):
        records = [
            json.loads(r[0])
            for r in self.db.execute(
                "SELECT record FROM pairs WHERE epoch=? AND track=? ORDER BY rowid",
                (row["epoch"], row["name"]),
            )
        ]
        return judge(records, json.loads(row["checks"]), row["metric"])

    def _transition(self, row, state, reason):
        self.db.execute(
            "UPDATE tracks SET state=? WHERE epoch=? AND name=?", (state, row["epoch"], row["name"])
        )
        self._record(
            "track_state", track=row["name"], previous=row["state"], state=state, reason=reason
        )

    def pair(self, name: str, record: dict, *, epoch: int):
        number(epoch, "epoch", 1, 2**63 - 1)
        with self._transaction():
            s, _, _ = self._scope()
            if epoch != s["epoch"]:
                raise HabitatError("pair belongs to a different epoch")
            row = self._track(name, epoch)
            try:
                validate_pair(record, json.loads(row["checks"]))
            except ValueError as exc:
                raise HabitatError(str(exc)) from exc
            encoded = dump(record)
            seen = self.db.execute(
                "SELECT record FROM pairs WHERE epoch=? AND track=? AND (name=? OR input_id=?)",
                (epoch, name, record["case"], record["input_id"]),
            ).fetchone()
            if seen:
                if seen[0] == encoded:
                    return {"track": name, "state": row["state"], "duplicate": True}
                raise HabitatError("case or input id already used on this track")
            if row["state"] in ("reverted", "rejected"):
                raise HabitatError("closed track, use a new comparison")
            self.db.execute(
                "INSERT INTO pairs VALUES(?,?,?,?,?)",
                (epoch, name, record["case"], record["input_id"], encoded),
            )
            self._record("pair", track=name, case=record["case"], input_id=record["input_id"])
            result = self._score(row)
            if result["decision"] == "promote":
                state = "active" if s["automatic"] or row["state"] == "active" else "ready"
            elif row["state"] == "active":
                state = "reverted"
            else:
                state = "rejected" if result["decision"] == "reject" else "collect"
            if state != row["state"]:
                self._transition(row, state, result["reasons"] or ["evidence gate passed"])
            return {"track": name, "state": state, "evaluation": result}

    def set_track(self, name: str, *, epoch: int, action: str):
        """Explicit operator action. Approval cannot skip the evidence gate."""
        number(epoch, "epoch", 1, 2**63 - 1)
        with self._transaction():
            if self._scope()[0]["epoch"] != epoch:
                raise HabitatError("track belongs to a different epoch")
            row = self._track(name, epoch)
            if (
                action == "approve"
                and row["state"] == "ready"
                and self._score(row)["decision"] == "promote"
            ):
                state = "active"
            elif action == "rollback" and row["state"] in ("active", "ready"):
                state = "reverted"
            else:
                raise HabitatError("invalid transition for the current track")
            self._transition(row, state, "operator")
            return {"track": name, "state": state, "epoch": epoch}

    def comparison(self, name: str, *, epoch: int | None = None):
        with self._transaction():
            if epoch is None:
                epoch = self._scope()[0]["epoch"]
            number(epoch, "epoch", 1, 2**63 - 1)
            row = self._track(name, epoch)
            return {
                "epoch": epoch,
                "track": name,
                "state": row["state"],
                "baseline": row["baseline"],
                "candidate": row["candidate"],
                "evaluation": self._score(row),
            }

    def advice(self, track: str):
        with self._transaction():
            s, cards, _ = self._scope()
            row = self._track(track, s["epoch"])
            choice = "candidate" if row["state"] == "active" else "baseline"
            return {
                "epoch": s["epoch"],
                "track": track,
                "state": row["state"],
                "choice": choice,
                "guide": _public(cards[row[choice]]),
                "advisory_only": True,
            }

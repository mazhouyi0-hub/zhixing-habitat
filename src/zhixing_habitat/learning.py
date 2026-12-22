"""Online replay, with a training stream, untouched probes and a rollback stack."""

from __future__ import annotations

import json

from . import accelerator
from .catalog import Catalog, _public
from .focus import opted_out, select
from .retrieval import Index, Sample, compare, evaluate, propose
from .store import HabitatError, dump, identifier, number, string


class Learning(Catalog):
    def _chain(self, s):
        """Head first. The chain is local to an epoch; a prior scope cannot win."""
        chain = []
        parent = s["head"]
        while parent:
            row = self.db.execute(
                "SELECT * FROM policies WHERE epoch=? AND id=? AND state='active'",
                (s["epoch"], parent),
            ).fetchone()
            if not row or row["parent"] >= parent:
                raise HabitatError("invalid local policy chain")
            chain.append(row)
            parent = row["parent"]
        return chain

    def recall(self, query: str, limit=3, budget=900):
        query = string(query, "query", 500)
        number(limit, "limit", 1, 8)
        number(budget, "budget", 80, 4000)
        if opted_out(query):
            return {
                "mode": "no_history",
                "cards": [],
                "omitted": 0,
                "characters": 2,
                "advisory_only": True,
                "engine": "none",
                "policy": 0,
            }
        with self._transaction():
            s, cards, excluded = self._scope()
            if query.startswith(("@brief", "@topics", "@read:")):
                return {
                    "epoch": s["epoch"],
                    "policy": 0,
                    "profile": s["profile"],
                    "engine": "selected",
                    "omitted": 0,
                    "excluded": len(excluded),
                    "advisory_only": True,
                    **select(self.identity, s["epoch"], cards, query, budget),
                }
            tested = (limit, budget) == (3, 900)
            rules = [json.loads(p["change"]) for p in self._chain(s)] if tested else []
            (keys, omitted), engine = accelerator.select(
                self, s, cards, query, rules, limit, budget
            )
            values = [_public(cards[k]) for k in keys]
            return {
                "epoch": s["epoch"],
                "policy": s["head"] if tested else 0,
                "profile": s["profile"],
                "mode": "default" if tested else "custom_budget_baseline",
                "cards": values,
                "engine": engine,
                "omitted": omitted,
                "excluded": len(excluded),
                "characters": len(dump(values)),
                "advisory_only": True,
            }

    def _samples(self, epoch):
        return [
            Sample.load(r)
            for r in self.db.execute("SELECT * FROM samples WHERE epoch=? ORDER BY seq", (epoch,))
        ]

    @staticmethod
    def _conflict(index, sample, rules):
        # Compare with all older prefixes, including plain search. An alias
        # farther down the stack might have been the source of a false hit.
        current = index.predict(sample, rules)
        return any(
            compare(index.predict(sample, rules[n:]), current, sample.want) == "regression"
            for n in range(1, len(rules) + 1)
        )

    def _restore(self, s, index, *, reason, case=None):
        chain = self._chain(s)
        rules = [json.loads(p["change"]) for p in chain]
        samples = self._samples(s["epoch"])
        skipped = []
        for depth in range(1, len(chain) + 1):
            failure = next((p for p in samples if self._conflict(index, p, rules[depth:])), None)
            if failure is None:
                if skipped:
                    self._record("unsafe_parent", skipped=skipped)
                return self._unwind(s, chain[:depth], reason, case)
            skipped.append({"policy": chain[depth]["id"], "case": failure.name})
        raise HabitatError("no safe restoration found")

    def _counterexample(self, s, index, sample):
        if not s["head"]:
            return []
        rules = [json.loads(p["change"]) for p in self._chain(s)]
        if self._conflict(index, sample, rules):
            return self._restore(s, index, reason="counterexample", case=sample.name)
        return []

    def _unwind(self, s, rows, reason, case=None):
        withdrawn = [r["id"] for r in rows]
        parent = rows[-1]["parent"]
        self.db.executemany(
            "UPDATE policies SET state='reverted' WHERE id=?", [(n,) for n in withdrawn]
        )
        self.db.execute("UPDATE settings SET head=?", (parent,))
        self._record("revert", policies=withdrawn, restored=parent, reason=reason, case=case)
        cutoff = self.db.execute(
            "SELECT MAX(seq) FROM samples WHERE epoch=?", (s["epoch"],)
        ).fetchone()[0]
        self._rebase(s["epoch"], parent, cutoff)
        return withdrawn

    def rollback(self, policy: int):
        number(policy, "policy", 1, 2**63 - 1)
        with self._transaction():
            s, cards, _ = self._scope()
            if s["head"] != policy:
                raise HabitatError("only the current head can be rolled back")
            changed = self._restore(s, Index(cards, s["salt"]), reason="operator")
            return {"reverted": changed, "policy": self._settings()["head"]}

    def _pending(self, epoch):
        return self.db.execute(
            "SELECT * FROM policies WHERE epoch=? AND state IN ('frozen','ready') ORDER BY id",
            (epoch,),
        ).fetchall()

    def _freeze(self, epoch, parent, change, cutoff):
        cursor = self.db.execute(
            """INSERT INTO policies(epoch,parent,after_sample,change,state,evidence)
               VALUES(?,?,?,?,'frozen','{}')""",
            (epoch, parent, cutoff, dump(change)),
        )
        self._record(
            "freeze",
            candidate=cursor.lastrowid,
            after=cutoff,
            add=change["add"],
            hide=change["hide"],
        )
        return cursor.lastrowid

    def _promote(self, row, cutoff):
        self.db.execute("UPDATE policies SET state='active' WHERE id=?", (row["id"],))
        self.db.execute("UPDATE settings SET head=?", (row["id"],))
        self._record("activate", policy=row["id"], parent=row["parent"])
        self._rebase(row["epoch"], row["id"], cutoff)

    def _rebase(self, epoch, parent, cutoff):
        # The parent changed. Keep each earlier receipt intact, freeze another
        # candidate with a new ID and demand *new* checks for the combined policy.
        active_terms = {json.loads(p["change"])["term"] for p in self._chain(self._settings())}
        for prior in self._pending(epoch):
            self.db.execute("UPDATE policies SET state='superseded' WHERE id=?", (prior["id"],))
            change = json.loads(prior["change"])
            if change["term"] not in active_terms:
                new = self._freeze(epoch, parent, change, cutoff)
                self._record("refreeze", previous=prior["id"], candidate=new)

    def _assess(self, s, index, *, approve=None):
        epoch = s["epoch"]
        samples = self._samples(epoch)
        current = [json.loads(p["change"]) for p in self._chain(s)]
        pending = self._pending(epoch)
        if approve is not None and not any(
            r["id"] == approve and r["state"] == "ready" for r in pending
        ):
            raise HabitatError("that policy is not ready in this scope")
        if approve is None and samples:
            attempted = {
                p[0]
                for p in self.db.execute(
                    "SELECT change FROM policies WHERE epoch=? AND state!='superseded'", (epoch,)
                )
            }
            teaching = [e for e in samples if e.split == "teach"]
            delta = propose(index, teaching, current, attempted)
            if delta:
                self._freeze(epoch, s["head"], delta, samples[-1].seq)
                pending = self._pending(epoch)
        if not pending:
            return {"decision": "collect", "policy": s["head"], "epoch": epoch}

        # Every candidate has an independent cutoff. A stalled term does not
        # block investigation of a different word. Activate at most one per turn.
        assessments = []
        for row in pending:
            if row["parent"] != s["head"]:
                raise HabitatError("invalid candidate parent")
            change = json.loads(row["change"])
            result = evaluate(index, samples, current, change, row["after_sample"])
            state = {"reject": "rejected", "promote": "ready", "hold": "frozen"}[result["decision"]]
            if state != row["state"] or dump(result) != row["evidence"]:
                self.db.execute(
                    "UPDATE policies SET state=?,evidence=? WHERE id=?",
                    (state, dump(result), row["id"]),
                )
            if state != row["state"]:
                self._record(state, candidate=row["id"], evidence=result)
            assessments.append((row, state, result))

        # Prefer the explicitly requested ID or the earliest eligible proposal.
        ready = next(
            (
                a
                for a in assessments
                if a[1] == "ready" and (approve is None or a[0]["id"] == approve)
            ),
            None,
        )
        row, state, result = ready or assessments[-1]
        if ready and (s["automatic"] or approve is not None):
            self._promote(row, samples[-1].seq)
            state = "active"
        return {
            "decision": state,
            "candidate": row["id"],
            "epoch": epoch,
            "policy": self._settings()["head"],
            "evidence": result,
        }

    def _observe(self, s, index, *, case, split, query, want):
        if isinstance(query, str) and (
            query.strip().startswith(("@brief", "@topics", "@read:")) or opted_out(query)
        ):
            raise HabitatError("do not label a selection or opt-out request")
        identifier(case, "case")
        if split not in ("teach", "check"):
            raise HabitatError("split must be teach or check")
        if not isinstance(want, list) or len(want) > 3:
            raise HabitatError("want must be a list of zero to three current card keys")
        for k in want:
            if identifier(k) not in index.cards:
                raise HabitatError("requested card not live in this scope")
        if len(set(want)) != len(want) or len(dump([_public(index.cards[k]) for k in want])) > 900:
            raise HabitatError("wanted cards must be unique and fit the replay budget")
        features = index.features(string(query, "query", 500))
        if not features:
            raise HabitatError("no indexable query terms")
        wanted, encoded = dump(sorted(want)), dump(sorted(features))
        existing = self.db.execute(
            "SELECT * FROM samples WHERE epoch=? AND (name=? OR features=?)",
            (s["epoch"], case, encoded),
        ).fetchone()
        if existing:
            if (existing["name"], existing["split"], existing["features"], existing["wanted"]) == (
                case,
                split,
                encoded,
                wanted,
            ):
                return {"decision": "duplicate", "epoch": s["epoch"], "policy": s["head"]}
            raise HabitatError("case or normalized query already used in this scope")
        cursor = self.db.execute(
            "INSERT INTO samples(epoch,name,split,features,wanted) VALUES(?,?,?,?,?)",
            (s["epoch"], case, split, encoded, wanted),
        )
        item = Sample(cursor.lastrowid, case, split, features, frozenset(want))
        self._record("observe", sample=case, split=split, want=sorted(want))
        reverts = self._counterexample(s, index, item)
        if reverts:
            return {
                "decision": "reverted",
                "policies": reverts,
                "case": case,
                "epoch": s["epoch"],
                "policy": self._settings()["head"],
            }
        return self._assess(s, index)

    def observe(self, *, case: str, split: str, query: str, want: list[str], epoch: int):
        """Trusted external labels. A label is valid only for the captured epoch."""
        number(epoch, "epoch", 1, 2**63 - 1)
        with self._transaction():
            s, cards, _ = self._scope()
            if epoch != s["epoch"]:
                raise HabitatError("observation belongs to a different epoch")
            return self._observe(
                s, Index(cards, s["salt"]), case=case, split=split, query=query, want=want
            )

    def evolve(self, *, approve: int | None = None):
        if approve is not None:
            number(approve, "candidate", 1, 2**63 - 1)
        with self._transaction():
            s, cards, _ = self._scope()
            return self._assess(s, Index(cards, s["salt"]), approve=approve)

    def triage(self):
        """Rank evidence for review. Never infer a deletion from low usage."""
        with self._transaction():
            s, cards, excluded = self._scope()
            rules = [json.loads(p["change"]) for p in self._chain(s)]
            index = Index(cards, s["salt"])
            evidence = {k: {"hits": 0, "misses": 0, "unwanted": 0} for k in index.cards}
            examined = 0
            for row in self.db.execute(
                "SELECT * FROM samples WHERE epoch=? AND split='check'", (s["epoch"],)
            ):
                examined += 1
                sample = Sample.load(row)
                hits = index.predict(sample, rules)
                for key in hits | sample.want:
                    label = (
                        "unwanted"
                        if key not in sample.want
                        else "hits"
                        if key in hits
                        else "misses"
                    )
                    evidence[key][label] += 1
            groups = {"supported": [], "review": [], "untested": [], "guide_only": []}
            for key in cards:
                if key not in evidence:
                    groups["guide_only"].append(key)
                    continue
                e = evidence[key]
                if e["unwanted"] or e["misses"]:
                    groups["review"].append(key)
                elif e["hits"]:
                    groups["supported"].append(key)
                else:
                    groups["untested"].append(key)
            return {
                "epoch": s["epoch"],
                "checked_queries": examined,
                "groups": groups,
                "excluded": excluded,
                "replay": evidence,
            }

    def policies(self):
        with self._transaction():
            s, _, _ = self._scope()
            return {
                "epoch": s["epoch"],
                "head": s["head"],
                "policies": [
                    {
                        k: (json.loads(v) if k in ("evidence", "change") else v)
                        for k, v in dict(row).items()
                    }
                    for row in self.db.execute(
                        "SELECT * FROM policies WHERE epoch=? ORDER BY id", (s["epoch"],)
                    )
                ],
            }

"""Private workspace, transactions and small, strict input types."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

# The public schema. Reject stores created by the pre-release single-rule prototype.
VERSION = 2
STATE = ".zhixing"
DATABASE = "habitat.sqlite3"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
SCHEMA = """
CREATE TABLE settings (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    identity TEXT UNIQUE NOT NULL, root TEXT NOT NULL,
    salt BLOB NOT NULL, profile TEXT NOT NULL, automatic INTEGER NOT NULL,
    epoch INTEGER NOT NULL, fingerprint TEXT NOT NULL, head INTEGER NOT NULL
);
CREATE TABLE journal (
    seq INTEGER PRIMARY KEY, created TEXT NOT NULL, epoch INTEGER NOT NULL,
    operation TEXT NOT NULL, details TEXT NOT NULL
);
CREATE TABLE accelerator (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    epoch INTEGER NOT NULL, head INTEGER NOT NULL, abi TEXT NOT NULL,
    payload BLOB NOT NULL, digest TEXT NOT NULL, stats TEXT NOT NULL
);
CREATE TABLE cards (
    key TEXT NOT NULL, rev INTEGER NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
    body TEXT NOT NULL, tags TEXT NOT NULL, source TEXT NOT NULL, expires TEXT,
    watch TEXT, digest TEXT, retired INTEGER NOT NULL, PRIMARY KEY(key, rev)
);
CREATE TABLE inbox (
    id INTEGER PRIMARY KEY, created TEXT NOT NULL, note TEXT NOT NULL, state TEXT NOT NULL
);
CREATE TABLE samples (
    seq INTEGER PRIMARY KEY, epoch INTEGER NOT NULL, name TEXT NOT NULL,
    split TEXT NOT NULL, features TEXT NOT NULL, wanted TEXT NOT NULL,
    UNIQUE(epoch, name), UNIQUE(epoch, features)
);
CREATE TABLE policies (
    id INTEGER PRIMARY KEY, epoch INTEGER NOT NULL, parent INTEGER NOT NULL,
    after_sample INTEGER NOT NULL, change TEXT NOT NULL, state TEXT NOT NULL,
    evidence TEXT NOT NULL
);
CREATE TABLE tracks (
    epoch INTEGER NOT NULL, name TEXT NOT NULL,
    baseline TEXT NOT NULL, candidate TEXT NOT NULL,
    checks TEXT NOT NULL, metric TEXT NOT NULL, state TEXT NOT NULL,
    PRIMARY KEY(epoch, name)
);
CREATE TABLE pairs (
    epoch INTEGER NOT NULL, track TEXT NOT NULL, name TEXT NOT NULL,
    input_id TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(epoch, track, name),
    UNIQUE(epoch, track, input_id),
    FOREIGN KEY(epoch,track) REFERENCES tracks(epoch,name)
);
"""


class HabitatError(ValueError):
    """A rejected request. No partial updates should be committed."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def dump(value) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def identifier(value, label="id") -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise HabitatError(f"{label} must be a short ASCII identifier (letters, digits, . _ -)")
    return value


def string(value, label: str, maximum: int) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > maximum
        or re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]", value)
    ):
        raise HabitatError(f"{label} must contain 1..{maximum} printable characters")
    return value.strip()


def number(value, label: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise HabitatError(f"{label} must be an integer in {low}..{high}")
    return value


def _not_link(path: Path, *, regular=False) -> None:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise HabitatError("symlinks and reparse points are not accepted here")
    if regular and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise HabitatError("expected a single-link regular file")


def project_root(path: str | Path) -> Path:
    raw = Path(path).absolute()
    # Validate the path as supplied, before resolve() erases junctions.
    # Check ancestors too on Windows, including directory reparse points.
    for parent in reversed(raw.parents):
        if parent != parent.parent and os.name == "nt":
            _not_link(parent)
    _not_link(raw)
    root = raw.resolve(strict=True)
    if not root.is_dir() or root == root.parent:
        raise HabitatError("select a trusted project directory")
    return root


def source_bytes(root: Path, relative: str) -> bytes:
    """Read one deliberately bound, small, regular source. Never follow a link."""
    name = string(relative, "watch path", 240)
    parts = name.split("/")
    if (
        name != relative
        or "\\" in name
        or ":" in name
        or any(
            not p
            or p.startswith(".")
            or p.endswith((" ", "."))
            or (os.path.isreserved(p) if hasattr(os.path, "isreserved") else Path(p).is_reserved())
            for p in parts
        )
    ):
        raise HabitatError("watch requires a safe relative path with forward slashes")
    path = root
    for i, p in enumerate(parts):
        path /= p
        _not_link(path, regular=i == len(parts) - 1)
    if not path.resolve(strict=True).is_relative_to(root):
        raise HabitatError("source outside project")
    with path.open("rb") as f:
        raw = f.read(2_000_001)
    if len(raw) > 2_000_000:
        raise HabitatError("source exceeds 2 MB")
    return raw


def source_digest(root: Path, relative: str) -> str:
    return hashlib.sha256(source_bytes(root, relative)).hexdigest()


def state_file(root: Path) -> Path:
    folder = root / STATE
    if not folder.is_dir():
        raise HabitatError("no local Habitat here, run init in the intended project")
    _not_link(folder)
    db = folder / DATABASE
    _not_link(db, regular=True)
    for suffix in ("-wal", "-shm", "-journal"):
        extra = db.with_name(db.name + suffix)
        if os.path.lexists(extra):
            try:
                _not_link(extra, regular=True)
            except FileNotFoundError:  # A concurrent transaction just closed.
                pass
    return db


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize(path: str | Path, *, auto=False, profile="default") -> dict:
    root = project_root(path)
    identifier(profile, "profile")
    if type(auto) is not bool:
        raise HabitatError("auto must be boolean")
    folder = root / STATE
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError as e:
        raise HabitatError("state already exists, use status instead of reinitializing") from e
    # A crash leaves a visible, non-reusable directory. Never erase a predecessor.
    with (folder / ".gitignore").open("x", encoding="utf-8") as f:
        f.write("*\n")
    (folder / DATABASE).touch(mode=0o600, exist_ok=False)
    db = connect(state_file(root))
    identity = secrets.token_hex(12)
    try:
        db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
        db.execute(f"PRAGMA user_version={VERSION}")
        db.execute(
            "INSERT INTO settings VALUES(1,?,?,?,?,?,1,?,0)",
            (identity, str(root), secrets.token_bytes(16), profile, auto, fingerprint(profile, {})),
        )
        db.execute(
            "INSERT INTO journal(created,epoch,operation,details) VALUES(?,1,'init',?)",
            (now(), dump({"auto": auto, "profile": profile})),
        )
        db.commit()
    finally:
        db.close()
    return {"identity": identity, "automatic": auto, "profile": profile, "epoch": 1}


def fingerprint(profile: str, cards: dict) -> str:
    data = [profile, sorted((k, v["rev"]) for k, v in cards.items())]
    return hashlib.sha256(dump(data).encode()).hexdigest()


class Store:
    init = staticmethod(initialize)

    def __init__(self, project: str | Path):
        self.root = project_root(project)
        self.db = connect(state_file(self.root))
        try:
            if self.db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
                raise HabitatError("unknown state version")
            row = self._settings()
            if not row or Path(row["root"]) != self.root:
                raise HabitatError("database belongs to another project location")
            self.identity = row["identity"]
        except BaseException:
            self.db.close()
            raise

    def _settings(self):
        return self.db.execute("SELECT * FROM settings WHERE singleton=1").fetchone()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _record(self, operation: str, **details):
        self.db.execute(
            "INSERT INTO journal(created,epoch,operation,details) VALUES(?,?,?,?)",
            (now(), self._settings()["epoch"], operation, dump(details)),
        )

    def history(self, limit=20) -> list[dict]:
        """Newest first. Never includes source text, query strings or feedback."""
        number(limit, "limit", 1, 200)
        rows = self.db.execute("SELECT * FROM journal ORDER BY seq DESC LIMIT ?", (limit,))
        return [{**dict(r), "details": json.loads(r["details"])} for r in rows]

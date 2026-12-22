"""Operator CLI and narrow client entrypoints. JSON on stdout, errors on stderr."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from importlib.resources import files
from pathlib import Path

from . import Habitat, HabitatError, __version__
from .notes import read_note, unique_fields
from .store import dump


def parser():
    p = argparse.ArgumentParser(
        prog="zhixing",
        description="Project-local context and method learning.",
        allow_abbrev=False,
        epilog="Try: zhixing demo  |  zhixing init --auto  |  zhixing status",
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--project", type=Path, default=Path("."), help="exact local project directory")
    p.add_argument("--pretty", action="store_true", help="indent JSON for reading")
    sub = p.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        return sub.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)

    def epoch(cmd):
        cmd.add_argument(
            "--epoch", type=int, required=True, help="epoch printed by status or recall"
        )

    d = command("demo", "Run an isolated replay. Does not initialize this project.")
    d.add_argument("--html", type=Path, help="create a new offline report")
    d.add_argument("--json", action="store_true", help="emit machine-readable evidence")
    command("skill", "Print the portable skill to stdout.")
    command("serve", "Serve recall, advice and untrusted feedback over MCP stdio.")
    i = command("init", "Create private state inside an existing trusted directory.")
    i.add_argument("--auto", action="store_true", help="allow evidence-gated local recommendations")
    i.add_argument(
        "--example", action="store_true", help="seed a new scratch project with ten fictional cards"
    )
    i.add_argument("--profile", default="default", help="opaque model/toolchain version label")
    command("status", "Check source validity and show the current epoch.")
    command("engine", "Inspect local lexical calibration. Pause it for this scope.").add_argument(
        "--pause", action="store_true"
    )
    command("profile", "Start a fresh evidence scope when the environment changes.").add_argument(
        "name"
    )
    command("cards", "Show the latest revision and eligibility of every card.")
    put = command("put", "Add a curated card or explicitly revise an existing one.")
    put.add_argument("key")
    for arg in ("title", "body", "source"):
        put.add_argument("--" + arg, required=True)
    put.add_argument(
        "--kind", default="fact", choices=("fact", "tool", "method", "caution", "guide")
    )
    put.add_argument("--tag", dest="tags", action="append")
    put.add_argument("--watch", help="project-relative source file, e.g. docs/policy.md")
    put.add_argument("--expires", help="first invalid day in UTC (YYYY-MM-DD)")
    put.add_argument("--if-rev", type=int, help="required to replace an existing key")
    command("load", "Import a JSON array of curated cards atomically from stdin.")
    command("sync-note", "Sync a reviewed zhixing block in a local Markdown file.").add_argument(
        "path"
    )
    command("triage", "Separate evidence-backed, untested and ineligible cards without deletion.")
    ret = command("retire", "Exclude a card from live results, retaining local history.")
    ret.add_argument("key")
    ret.add_argument("--if-rev", type=int, required=True)
    r = command("recall", "Retrieve short, advisory, project-local context.")
    r.add_argument(
        "query",
        help="keywords, @brief for cautions, @topics for titles, or a returned @read: reference",
    )
    r.add_argument("--limit", type=int, default=3)
    r.add_argument("--budget", type=int, default=900)
    command(
        "feedback", "Queue an untrusted suggestion. Never used directly for learning."
    ).add_argument("note")
    command("inbox", "Show pending suggestions as untrusted data.")
    command("dismiss", "Clear a reviewed suggestion from the inbox.").add_argument("item", type=int)
    o = command("observe", "Record one externally checked outcome. Each new label drives a cycle.")
    epoch(o)
    o.add_argument("case")
    o.add_argument("split", choices=("teach", "check"))
    o.add_argument("query")
    answer = o.add_mutually_exclusive_group(required=True)
    answer.add_argument("--want", nargs="+", help="exact expected keys")
    answer.add_argument("--none", action="store_true", help="expect abstention")
    command("policies", "Inspect current-scope candidates, failures and replay evidence.")
    command("evolve", "Re-evaluate the next eligible change.").add_argument("--approve", type=int)
    command("rollback", "Withdraw the active retrieval policy by ID.").add_argument(
        "policy", type=int
    )
    tr = command("track", "Register a fixed comparison between two guide cards.")
    tr.add_argument("name")
    tr.add_argument("baseline")
    tr.add_argument("candidate")
    tr.add_argument("--checks", nargs="+", required=True)
    tr.add_argument("--metric", choices=("tokens", "elapsed_ms"), default="tokens")
    pair = command("pair", "Verify a comparison observation from JSON stdin and update advice.")
    pair.add_argument("name")
    epoch(pair)
    command("advice", "Read the current advisory guide for a track.").add_argument("track")
    cp = command("comparison", "Inspect paired outcomes for this or a previous epoch.")
    cp.add_argument("name")
    cp.add_argument("--epoch", type=int)
    control = command("set-track", "Approve a qualified comparison or withdraw it.")
    control.add_argument("name")
    control.add_argument("action", choices=("approve", "rollback"))
    epoch(control)
    command("history", "List recent decisions (newest first).").add_argument(
        "--limit", type=int, default=20
    )
    return p


def _read_json():
    if sys.stdin.isatty():
        raise HabitatError("supply JSON on standard input")
    data = sys.stdin.buffer.read(2_000_001)
    if len(data) > 2_000_000:
        raise HabitatError("JSON input exceeds 2 MB")
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError) as exc:
        raise HabitatError("invalid UTF-8 JSON, check for duplicate keys") from exc


def dispatch(args):
    command = args.command
    root = args.project
    if command == "init":
        example = (
            read_note(files("zhixing_habitat").joinpath("assets/handbook.md").read_bytes())
            if args.example
            else None
        )
        result = Habitat.init(root, auto=args.auto, profile=args.profile)
        if example:
            with Habitat(root) as h:
                h.load(example)
                return {"fixture": True, **h.status()}
        return result
    if command == "serve":
        from .mcp_server import serve

        return serve(root)
    if command == "demo":
        from .demo import run, summary

        result = run()
        if args.html:
            from .report import write_report

            write_report(result, args.html)
        if args.json:
            return result
        print(summary(result))
        if args.html:
            print(f"Saved offline report: {args.html}")
        return None
    if command == "skill":
        print(
            files("zhixing_habitat").joinpath("assets/SKILL.md").read_text(encoding="utf-8"), end=""
        )
        return None
    params = {k: v for k, v in vars(args).items() if k not in ("project", "command", "pretty")}
    # Do not wait for pipeline input with an open database connection.
    if command in ("load", "pair"):
        params["records" if command == "load" else "record"] = _read_json()
    if command == "observe":
        if params.pop("none"):
            params["want"] = []
    with Habitat(root) as session:
        # Only argparse's declared subcommands reach here.
        return getattr(session, command.replace("-", "_"))(**params)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        value = dispatch(args)
        if value is not None:
            print(json.dumps(value, ensure_ascii=False, indent=2) if args.pretty else dump(value))
    except (HabitatError, sqlite3.Error, OSError, ValueError) as exc:
        print(dump({"error": str(exc)}), file=sys.stderr)
        return 2
    return 0

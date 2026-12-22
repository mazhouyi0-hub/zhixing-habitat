"""Generate the self-contained demo report from a completed replay."""

import json
from importlib.resources import files
from pathlib import Path

from .store import HabitatError


def write_report(report: dict, path: Path):
    if path.suffix.lower() != ".html":
        raise HabitatError("choose a new .html file")
    template = files("zhixing_habitat").joinpath("assets/report.html").read_text(encoding="utf-8")
    payload = json.dumps(report, ensure_ascii=True).replace("<", r"\u003c").replace(">", r"\u003e")
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(template.replace("__HABITAT_REPORT__", payload))

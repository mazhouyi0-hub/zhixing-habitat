"""Build a standalone, dependency-free CLI from the tracked package sources."""

import argparse
import zipfile
from pathlib import Path


def build(target: Path):
    base = Path(__file__).resolve().parents[1]
    pkg = base / "src" / "zhixing_habitat"
    files = sorted(pkg.glob("*.py")) + [
        pkg / "assets" / n for n in ("SKILL.md", "handbook.md", "report.html")
    ]
    if target.suffix != ".pyz":
        raise ValueError("choose a new .pyz file")
    with zipfile.ZipFile(target, "x") as z:

        def add(name, data):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o644 << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)

        add("__main__.py", b"from zhixing_habitat.cli import main\nraise SystemExit(main())\n")
        add("LICENSE", (base / "LICENSE").read_bytes())
        for file in files:
            if (
                not file.is_file()
                or file.is_symlink()
                or not file.resolve().is_relative_to(pkg.resolve())
            ):
                raise ValueError("invalid distribution source")
            add(file.relative_to(base / "src").as_posix(), file.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)

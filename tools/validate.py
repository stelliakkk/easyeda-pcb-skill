"""Validate repository integrity without a live editor, pip or a network connection."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/easyeda-pcb"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate():
    entries = list((ROOT / "skills").rglob("SKILL.md"))
    require(entries == [SKILL / "SKILL.md"], "Expected a single easyeda-pcb skill")
    front = entries[0].read_text(encoding="utf8").split("---", 2)[1]
    require("name: easyeda-pcb\n" in front and "description: " in front, "Bad frontmatter")
    for f in ROOT.rglob("*"):
        if not f.is_file() or any(k in f.relative_to(ROOT).parts for k in (".git", ".venv", "dist", "__pycache__")):
            continue
        if f.suffix == ".py":
            compile(f.read_bytes(), str(f), "exec")
        elif f.suffix == ".json":
            json.loads(f.read_text(encoding="utf-8-sig"))
        elif f.suffix == ".svg":
            ElementTree.parse(f)
        elif f.suffix == ".md":
            for target in re.findall(r"\]\(([^)\n]+)\)", f.read_text(encoding="utf8")):
                if target.startswith(("https://", "http://", "#", "mailto:")):
                    continue
                path = (f.parent / unquote(target.split("#")[0])).resolve()
                relative_root = SKILL if SKILL in f.parents else ROOT
                require(path.is_relative_to(relative_root) and path.exists(), f"{f}: {target}")
    for name in ("LICENSE", "LICENSE-easyeda-agent-open", "LICENSE-jlc-easyeda-pcb-routing",
                 "LICENSE-jlc-pcb-layout", "THIRD_PARTY_NOTICES.md"):
        require((SKILL / name).is_file(), "Missing license or notice " + name)


def exercise():
    cmds = (
        ("doctor.py --json", 0, "READY"),
        ("plan.py assets/plan.example.json --report", 0, "26"),
        ("check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --json", 0, "PASS"),
        ("check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --gate --json", 2, "INCOMPLETE"),
        ("check.py examples/indicator/open.json --netlist examples/indicator/netlist.json --gate --json", 1, "CU-OPEN"),
        ("schem.py erc examples/netlist.bad.json --strict --json", 1, "SCH-RELAY-FLYBACK"),
        ("rules.py clearance --voltage 800 --json", 2, "UNKNOWN"),
    )
    for command, expected, text in cmds:
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", *("scripts/"+command).split()],
                                cwd=SKILL, capture_output=True, encoding="utf8")
        require(result.returncode == expected and text in result.stdout,
                f"{command}: {result.returncode} {result.stdout[:500]} {result.stderr[:500]}")
    print(f"{len(cmds)} CLI checks passed")


def package():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / "easyeda-pcb.zip"
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "skills/easyeda-pcb"],
                                    cwd=ROOT).decode("utf8").split("\0")
    with ZipFile(target, "w", ZIP_DEFLATED) as output:
        for rel in sorted(filter(None, files)):
            f = ROOT / rel
            require(not f.is_symlink() and f.resolve().is_relative_to(SKILL), rel)
            output.write(f, f.relative_to(SKILL.parent).as_posix())
    with ZipFile(target) as archive:
        require(archive.testzip() is None and "easyeda-pcb/SKILL.md" in archive.namelist(), "Invalid package")
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    (dist / "SHA256SUMS.txt").write_text(sha + "  easyeda-pcb.zip\n", encoding="ascii", newline="\n")
    print(target.name, sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", action="store_true", help="Pack only Git-tracked skill files")
    args = parser.parse_args()
    validate()
    exercise()
    if args.package:
        package()

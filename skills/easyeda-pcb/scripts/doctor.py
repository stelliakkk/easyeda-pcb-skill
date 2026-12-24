"""Local package diagnostics. No EDA session, gateway, network or package installer required."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

import probe

ROOT = Path(__file__).resolve().parents[1]


def diagnose(root=ROOT):
    issues = []
    version = None
    for name in ("constraints", "circuit-blocks", "chip-variants", "jlc-profile"):
        try:
            obj = json.loads((root / "assets" / (name + ".json")).read_text(encoding="utf-8-sig"))
            if name == "constraints":
                version = obj["_meta"]["version"]
        except (OSError, ValueError, KeyError, TypeError):
            issues.append(name + ".json")
    for filename in ("board", "open", "netlist"):
        rel = "examples/indicator/" + filename + ".json"
        try:
            json.loads((root / rel).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            issues.append(rel)
    for path in ("SKILL.md", "design.md", "references/connection.md",
                 "examples/v2.snapshot.json", "examples/v2.netlist.json",
                 *("scripts/" + name + ".py" for name in
                   ("check", "connectivity", "electrical", "evidence", "gerber_check",
                    "capabilities", "idmatch", "teardrops", "tearcheck", "journal", "plan", "probe", "rules", "schem", "snap"))):
        if not (root / path).is_file():
            issues.append(path)
    if sys.version_info < (3, 10):
        issues.append("Python 3.10+ required")
    try:
        paths = probe.cli_paths()
        cli = "found" if len(paths) == 1 else "multiple" if paths else "not found"
    except (OSError, ValueError, subprocess.SubprocessError):
        cli = "check CLI path or discovery"
    return {"skill": version, "python": sys.version.split()[0],
            "offline": "CHECK" if issues else "READY", "issues": issues,
            "cli": cli, "node_optional": bool(shutil.which("node")),
            "plugin": "optional, not queried",
            "next": "probe.py --via cli" if cli == "found" else "offline / set EASYEDA_CLI_PATH"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = diagnose()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for key, value in result.items():
            print(f"{key:14} {value}")
    return 2 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())

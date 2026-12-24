"""Read-only CLI documentation contract probe. No session or editor calls."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Required call prefix (name, type), expected return type fragment.
CONTRACTS = {
    "PCB_Drc.check": (
        [
            ("strict", "boolean"),
            ("userInterface", "boolean"),
            ("includeVerboseError", "false"),
        ],
        "boolean",
    ),
    "PCB_Document.getRatlines": ([("options", "IPCB_RatlineQueryOptions")], "items"),
    "SYS_FileManager.getDocumentSource": ([], "string"),
    "PCB_ManufactureData.getGerberFile": ([("fileName", "string")], "File"),
    "DMT_EditorControl.waitForDocumentReady": (
        [("documentUuidOrTabId", "string"), ("timeoutMs", "number")],
        "boolean",
    ),
}


def assess(name, doc):
    required, ret = CONTRACTS[name]
    params = doc["params"]
    signature = [(p["name"], p["type"]) for p in params]
    actual = doc["returns"]["type"]
    match = (
        signature[: len(required)] == required
        and ret in actual
        and all(p.get("required") is False for p in params[len(required) :])
    )
    return {
        "status": "DOC_MATCH" if match else "REVIEW",
        "signature": signature,
        "returns": actual,
    }


def probe(exe):
    report = {}
    for name in CONTRACTS:
        cls, method = name.split(".")
        try:
            p = subprocess.run(
                [exe, "doc", "api", "--class-name", cls, "--method-name", method],
                capture_output=True,
                timeout=15,
                check=True,
            )
            data = json.loads(p.stdout)
            if data["ok"] is not True:
                raise ValueError("CLI query failed")
            report[name] = assess(name, data["value"])
        except (
            OSError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            subprocess.SubprocessError,
        ) as exc:
            report[name] = {"status": "UNKNOWN", "reason": type(exc).__name__}
    return report


def version(exe):
    if sys.platform != "win32":
        return None
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "(Get-Item -LiteralPath $env:EDA_VERSION_FILE).VersionInfo.FileVersion",
            ],
            env=dict(os.environ, EDA_VERSION_FILE=exe),
            capture_output=True,
            check=True,
            timeout=8,
        )
        return proc.stdout.decode("ascii").strip() or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--cli", default=os.getenv("EASYEDA_CLI_PATH"), help="absolute CLI path"
    )
    args = ap.parse_args()
    if args.cli:
        if not Path(args.cli).is_absolute() or not Path(args.cli).is_file():
            ap.error("Invalid CLI path")
        exe = args.cli
    else:
        paths = {
            str(Path(p).resolve())
            for name in ("lceda-pro", "easyeda-pro")
            if (p := shutil.which(name))
        }
        if len(paths) != 1:
            ap.error("Set --cli to a single trusted executable")
        exe = paths.pop()
    result = probe(exe)
    print(
        json.dumps(
            {
                "file_version": version(exe),
                "runtime_verified": False,
                "methods": result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if all(v["status"] == "DOC_MATCH" for v in result.values()) else 2


if __name__ == "__main__":
    sys.exit(main())

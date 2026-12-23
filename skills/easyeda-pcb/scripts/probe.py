"""Read-only EasyEDA Pro discovery. Never start a gateway or open a project."""
import os
import shutil
from pathlib import Path
import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import subprocess
import sys

QUERY = """const p=await eda.dmt_Project.getCurrentProjectInfo();
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();
return {name:p?.friendlyName,project:p?.uuid,document:d?.uuid,
type:d?.documentType,parent:d?.parentProjectUuid};"""


def cli_paths(explicit=None):
    """An explicit path is authoritative. Do not silently change clients."""
    configured = explicit or os.getenv("EASYEDA_CLI_PATH")
    if configured:
        exe = Path(configured).expanduser()
        if not exe.is_absolute() or not exe.is_file() or not os.access(exe, os.X_OK):
            raise ValueError("Invalid absolute CLI path")
        return [str(exe)]
    if sys.platform == "win32" and shutil.which("powershell.exe"):
        cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
               "Get-Process -Name lceda-pro,easyeda-pro -ErrorAction SilentlyContinue | "
               "Where-Object Path | Select-Object -ExpandProperty Path -Unique")
        paths = subprocess.run(["powershell.exe", "-NoProfile", "-Command", cmd],
                               capture_output=True, encoding="utf-8", timeout=8).stdout.splitlines()
        if paths:
            return paths
    paths = [shutil.which(name) for name in ("lceda-pro", "easyeda-pro")]
    if sys.platform == "darwin":
        for base in (Path("/Applications"), Path.home() / "Applications"):
            for name in ("lceda-pro", "easyeda-pro", "嘉立创EDA专业版", "EasyEDA Pro"):
                for exe in ("lceda-pro","easyeda-pro",name):
                    candidate = base / (name + ".app") / "Contents" / "MacOS" / exe
                    if candidate.is_file() and os.access(candidate, os.X_OK):
                        paths.append(str(candidate))
    return list(dict.fromkeys(str(Path(p).resolve()) for p in paths if p))


def probe_cli(args):
    paths = cli_paths(args.cli_path)
    if len(paths) != 1:
        return {"state": "no-client" if not paths else "multiple-clients", "paths": paths}
    exe = paths[0]

    def call(*params):
        proc = subprocess.run([exe, *params], capture_output=True, timeout=15)
        data = json.loads(proc.stdout or proc.stderr)
        if not data.get("ok") or proc.returncode:
            raise RuntimeError(data.get("error", "CLI failed"))
        return data["value"]

    sessions = [{k: s.get(k) for k in ("sessionId", "title", "status")}
                for s in call("session", "list") if s.get("status") == "alive"]
    eligible = [s for s in sessions if args.session is None or str(s["sessionId"]) == args.session]
    if len(eligible) != 1:
        return {"state": "select-session" if eligible else "no-match", "sessions": sessions}
    if eligible[0].get("sessionId") is None:
        raise ValueError("Missing session ID")
    sid = str(eligible[0]["sessionId"])
    return {"state": "connected", "exe": exe, "session": sid,
            "target": call("invoke", "--session", sid, "--code", QUERY)}


def request(port, path, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5 if payload else 1)
    try:
        body = json.dumps(payload) if payload else None
        conn.request("POST" if payload else "GET", path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} on {port}")
        return json.loads(response.read())
    finally:
        conn.close()


def probe_plugin(args):
    windows = []

    def is_bridge(port):
        try:
            health = request(port, "/health")
        except (OSError, http.client.HTTPException, ValueError, RuntimeError):
            return False
        return isinstance(health, dict) and health.get("service") == "easyeda-bridge"

    ports = [args.port] if args.port else range(49620, 49630)
    with ThreadPoolExecutor(max_workers=10) as pool:
        bridges = [p for p, ok in zip(ports, pool.map(is_bridge, ports)) if ok]
    for port in bridges:
        for item in request(port, "/eda-windows")["windows"]:
            if item.get("connected") and item.get("windowId") is not None:
                windows.append({"port": port, "window": item["windowId"]})
    eligible = [w for w in windows if args.window is None or str(w["window"]) == args.window]
    if len(eligible) != 1:
        return {"state": "select-window" if eligible else "no-match" if bridges else "no-bridge",
                "bridges": bridges, "windows": windows}
    selected = eligible[0]
    data = request(selected["port"], "/execute", {"windowId": selected["window"], "code": QUERY})
    if not data.get("success"):
        raise RuntimeError(data.get("error", "Plugin failed"))
    return {"state": "connected", **selected, "target": data["result"]}


def identity(result):
    t = result.get("target") or {}
    if (isinstance(t, dict) and result.get("state") == "connected" and t.get("project") and t.get("document") and t.get("type") is not None
            and t.get("parent") == t["project"]):
        return t["project"], t["document"], t["type"]
    return None


def run_probe(fn, args):
    try:
        return fn(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError,
            subprocess.SubprocessError, http.client.HTTPException) as exc:
        return {"state": "error", "detail": str(exc)[:400]}


def inspect_target(args):
    mode = args.via
    results = {}
    if mode in ("auto", "cli", "both"):
        results["cli"] = run_probe(probe_cli, args)
    # Never switch silently from an ambiguous client, missing session or failed call.
    fallback = (mode == "auto" and args.allow_plugin and not args.session
                and results["cli"].get("state") == "no-client")
    if mode in ("plugin", "both") or fallback:
        results["plugin"] = run_probe(probe_plugin, args)
    if mode == "both":
        left, right = identity(results["cli"]), identity(results["plugin"])
        status = ("unverified" if not left or not right else
                  "same-document" if left == right else "different-documents")
        return dict(results, comparison=status, selected=None), int(status != "same-document")
    channel = "plugin" if "plugin" in results else "cli"
    ok = bool(identity(results[channel]))
    return dict(results, comparison="single-document" if ok else "unverified",
                selected=channel if ok else None), int(not ok)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = ("auto", "cli", "plugin", "both")
    parser.add_argument("--via", choices=modes, default=os.getenv("EASYEDA_CONNECTION_MODE", "auto"))
    parser.add_argument("--allow-plugin", action="store_true",
                        default=os.getenv("EASYEDA_ALLOW_PLUGIN") == "1",
                        help="Allow auto to try an installed local bridge only if CLI is absent")
    parser.add_argument("--cli-path", help="Absolute path to a trusted CLI executable")
    parser.add_argument("--session", help="Exact CLI session ID")
    parser.add_argument("--window", help="Exact plugin window ID")
    parser.add_argument("--port", type=int, choices=range(49620, 49630), help="Limit bridge discovery")
    args = parser.parse_args(argv)
    if args.via not in modes:
        parser.error("Invalid EASYEDA_CONNECTION_MODE")
    if args.via == "plugin" and (args.session or args.cli_path):
        parser.error("Use --via cli or both for CLI selectors")
    if args.via in ("cli", "auto") and (args.window or args.port):
        parser.error("Use --via plugin or both for bridge selectors")
    data, status = inspect_target(args)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return status


if __name__ == "__main__":
    sys.exit(main())

"""Check EasyEDA Pro metric 4.5 TearDrop regions against an add manifest."""

import argparse
import json
import math
import re
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

START = "G04 TearDrop Start*"
END = "G04 TearDrop End*"
LAYERS = ("Gerber_TopLayer.GTL", "Gerber_BottomLayer.GBL")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def parse(text):
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    need(
        [s for s in lines if s.startswith(("%FS", "%MO"))]
        == ["%FSLAX45Y45*%", "%MOMM*%"]
        and lines[-1] == "M02*",
        "Expected complete metric 4.5 copper",
    )
    regions = []
    other = []
    apertures = {}
    active = False
    current = None
    dark = True
    for s in lines:
        if s == START:
            need(not active and dark, "Invalid or clear TearDrop section")
            active = True
        elif s == END:
            need(active and current is None, "Unexpected end")
            active = False
        elif active:
            if s == "G36*":
                need(current is None, "Nested region")
                current = []
            elif s == "G37*":
                need(
                    current and len(current) >= 4 and current[0] == current[-1],
                    "Invalid closure",
                )
                regions.append(current[:-1])
                current = None
            else:
                m = re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D0([12])\*", s)
                need(
                    current is not None and m and m[3] == ("1" if current else "2"),
                    "Unsupported contour: " + s[:70],
                )
                current.append((int(m[1]), int(m[2])))
        elif s.startswith("%ADD"):
            m = re.fullmatch(r"%ADD(\d+)(.+)\*%", s)
            need(m and m[1] not in apertures, "Invalid aperture")
            apertures[m[1]] = m[2]
        elif not s.startswith("G04"):
            if s.startswith("%LP"):
                dark = s == "%LPD*%"
            need(
                not s.startswith(
                    (
                        "%OF",
                        "%SF",
                        "%MI",
                        "%SR",
                        "%RO",
                        "%LM",
                        "%LR",
                        "%LS",
                        "%IPNEG",
                        "%IR",
                        "%AS",
                        "G91",
                        "G70",
                    )
                ),
                "Unsupported transform",
            )
            other.append(
                re.sub(r"^G54D(\d+)\*$", lambda m: "aperture " + apertures[m[1]], s)
            )
    need(not active, "Unterminated section")
    return regions, other


def read(path):
    with ZipFile(path) as z:
        names = z.namelist()
        need(len(names) <= 4096 and len(set(names)) == len(names), "Ambiguous archive")
        need(
            sorted(n for n in names if n.lower().endswith((".gtl", ".gbl")))
            == sorted(LAYERS),
            "Expected one pair of copper layers",
        )
        need(
            all(z.getinfo(n).file_size <= 32 * 1024 * 1024 for n in LAYERS),
            "Layer too large",
        )
        return [parse(z.read(n).decode("utf-8-sig")) for n in LAYERS]


def matches(a, b):
    if len(a) != len(b):
        return False
    for i, p in enumerate(b):
        if math.dist(a[0], p) <= 3:
            for sign in (-1, 1):
                if all(
                    math.dist(pt, b[(i + j * sign) % len(b)]) <= 3
                    for j, pt in enumerate(a)
                ):
                    return True
    return False


def verify(manifest, gerber, before=None):
    doc = json.loads(Path(manifest).read_text(encoding="utf8"))
    features = doc["features"]
    need(
        doc["mode"] == "add"
        and len(features) == len({f["id"] for f in features}) == doc["count"] > 0,
        "Invalid add manifest",
    )
    expected = {1: [], 2: []}
    for f in features:
        data = f["data"]
        p = data["path"]
        need(
            p[2] == "L" and len(p) % 2 and len(p) >= 9 and p[:2] == p[-2:],
            "Expected closed line polygon",
        )
        flat = p[:2] + p[3:-2]
        expected[data["layerId"]].append(
            [(x * 2540, y * 2540) for x, y in zip(flat[::2], flat[1::2], strict=True)]
        )
    base = read(before) if before else None
    result = {}
    for layer, (regions, other) in enumerate(read(gerber), 1):
        name = LAYERS[layer - 1]
        if base:
            old, commands = base[layer - 1]
            need(
                not old and commands == other,
                name + ": baseline already has tears or other commands changed",
            )
        pending = expected[layer]
        need(len(regions) == len(pending), name + ": count mismatch")
        for i, r in enumerate(regions):
            found = [j for j, path in enumerate(pending) if matches(path, r)]
            need(len(found) == 1, f"{name}: unexpected or ambiguous region {i + 1}")
            pending.pop(found[0])
        result[name] = len(regions)
    return dict(matched=result, other_commands_equal=True if base else None)


def native_counts(path):
    """Read {drc: verbose tree, rat: complete getRatlines response}."""
    doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))

    def count(nodes):
        need(isinstance(nodes, list), "Expected detailed DRC list")
        total = 0
        for row in nodes:
            need(isinstance(row, dict), "Unknown DRC entry")
            if "list" in row:
                need(row["list"], "Empty DRC category")
                total += count(row["list"])
            else:
                need(row.get("errorType"), "Unrecognized DRC leaf")
                total += 1
        return total

    rats = doc["rat"]
    need(
        isinstance(rats["items"], list)
        and rats["hasMore"] is False
        and rats.get("total", len(rats["items"])) == len(rats["items"]),
        "Incomplete ratline readback",
    )
    return {"drc": count(doc["drc"]), "ratlines": len(rats["items"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("gerber", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument(
        "--native", nargs=2, type=Path, metavar=("BASE_JSON", "NEW_JSON")
    )
    args = parser.parse_args()
    try:
        result = verify(args.manifest, args.gerber, args.before)
        if args.native:
            result["native"] = [native_counts(p) for p in args.native]
        print(json.dumps(result))
        if args.native and any(any(v.values()) for v in result["native"]):
            print("Review required: nonzero DRC or ratlines", file=sys.stderr)
            sys.exit(1)
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        BadZipFile,
        RuntimeError,
        OverflowError,
    ) as exc:
        print("Check failed:", exc, file=sys.stderr)
        sys.exit(2)

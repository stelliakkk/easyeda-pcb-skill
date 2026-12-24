"""Preview or add EasyEDA Pro V3 teardrops to a NEW local copy. No editor writes."""

import argparse
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def record(line):
    a, b = line.rstrip("\r\n").split("||", 1)
    b = b.removesuffix("|")
    return json.loads(a), json.loads(b) if b else {}


def load_board(path, board=None):
    ext = path.suffix.lower()
    require(
        ext in (".epcb2", ".epro2") and path.stat().st_size <= 96 * 1024**2,
        "Input must be .epcb2 or .epro2, up to 96 MiB",
    )
    blob = path.read_bytes()
    files = {}
    if ext == ".epro2":
        with ZipFile(io.BytesIO(blob)) as z:
            rows = z.infolist()
            require(
                len(rows) <= 4096 and sum(x.file_size for x in rows) <= 128 * 1024**2,
                "Archive exceeds limits",
            )
            for item in rows:
                n = item.filename
                require(
                    n not in files
                    and not item.flag_bits & 1
                    and "\\" not in n
                    and ".." not in n.split("/")
                    and ":" not in n
                    and not n.startswith("/"),
                    "Unsafe or encrypted archive",
                )
                files[n] = z.read(item)
            entries = [n for n in files if n.lower().endswith(".epru")]
            require(len(entries) == 1, "Expected one epru")
            content = files[entries[0]]
    else:
        content = blob
    bom = content.startswith(b"\xef\xbb\xbf")
    src = content.decode("utf-8-sig").splitlines(keepends=True)
    docs = []
    for i, line in enumerate(src):
        if not line.strip():
            continue
        if json.loads(line.partition("||")[0])["type"] == "DOCHEAD":
            _h, v = record(line)
            docs.append([i, v["docType"], v["uuid"]])
    choices = []
    fps = {}
    for j, (i, kind, uid) in enumerate(docs):
        if kind not in ("PCB", "FOOTPRINT"):
            continue
        end = docs[j + 1][0] if j + 1 < len(docs) else len(src)
        data = [(k, *record(src[k])) for k in range(i, end) if src[k].strip()]
        if (
            kind == "PCB"
            and (not board or uid == board)
            and any(h["type"] == "LINE" for k, h, p in data)
        ):
            choices.append((uid, data))
        if kind == "FOOTPRINT":
            require(uid not in fps, "Duplicate footprint")
            fps[uid] = data
    require(
        len(choices) == 1,
        "Select exactly one routed PCB with --board. Available: "
        + str([x[0] for x in choices]),
    )
    uid, data = choices[0]

    def pack():
        raw = (b"\xef\xbb\xbf" if bom else b"") + "".join(src).encode()
        if not files:
            return raw
        buf = io.BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as out:
            for n, b in files.items():
                out.writestr(n, raw if n == entries[0] else b)
        return buf.getvalue()

    return uid, data, fps, src, pack


def taper(x, y, ux, uy, r, w):
    # Sample tangent quadratic on either side of the track.
    a, b = 0.6 * r, 0.8 * r
    c = a + (b - w / 2) * b / a
    side = []
    for i in range(11):
        t = i / 10
        side.append(
            (
                a * (1 - t) ** 2 + 2 * c * (1 - t) * t + 2.25 * r * t * t,
                w / 2 + (b - w / 2) * (1 - t) ** 2,
            )
        )
    return [
        (round(x + u * ux - v * uy, 4), round(y + u * uy + v * ux, 4))
        for u, v in side + [(u, -v) for u, v in reversed(side)]
    ]


def outline_points(path):
    """Approximate signed circular arcs to 0.02 mil chord error."""
    require(len(path) >= 5 and isinstance(path[0], (float, int)), "Unsupported outline")
    pts = [tuple(path[:2])]
    i = 2
    while i < len(path):
        if path[i] == "ARC":
            _, deg, x, y = path[i : i + 4]
            i += 4
            require(0 < abs(deg) <= 180, "Unsupported arc sweep")
            ax, ay = pts[-1]
            t = math.radians(deg)
            scale = 0.5 / math.tan(t / 2)
            cx, cy = (ax + x) / 2 - (y - ay) * scale, (ay + y) / 2 + (x - ax) * scale
            r = math.hypot(ax - cx, ay - cy)
            require(0 < r < 1e7, "Invalid arc")
            steps = max(2, math.ceil(abs(t) * math.sqrt(r / 0.16)))
            alpha = math.atan2(ay - cy, ax - cx)
            for j in range(1, steps):
                beta = alpha + t * j / steps
                pts.append((cx + r * math.cos(beta), cy + r * math.sin(beta)))
        else:
            if path[i] == "L":
                i += 1
            x, y = path[i : i + 2]
            i += 2
            require(
                all(isinstance(q, (int, float)) for q in (x, y)), "Unsupported segment"
            )
        pts.append((x, y))
    return pts


def rectangular_taper(x, y, ux, uy, w, dimensions):
    width, height, degrees = dimensions
    ang = math.atan2(uy, ux) - math.radians(degrees)
    if min(abs(math.sin(ang)), abs(math.cos(ang))) > 1e-5:
        return None
    along, across = (width, height) if abs(math.cos(ang)) > 0.5 else (height, width)
    reach = along / 2
    spread = min(across * 0.375, w * 1.4)
    if spread < w * 0.68:
        return None
    flank = []
    for i in range(13):
        t = i / 12
        flank.append(
            (
                reach - min(1, reach / 5) + (1.2 * spread + 1) * t,
                w / 2 + (spread - w / 2) * (1 - t) ** 2,
            )
        )
    return [
        (round(x + u * ux - v * uy, 4), round(y + u * uy + v * ux, 4))
        for u, v in flank + [(u, -v) for u, v in reversed(flank)]
    ]


def plan(uid, data, fps, clearance, nets=(), rectangular=False):
    import shapely as g
    from shapely.affinity import rotate

    require(g.__version__.split(".")[0] == "2", "Install shapely>=2,<3")
    obs = []
    targets = []
    rects = {}
    skips = Counter()
    reserved = set()
    table = defaultdict(list)
    attrs = defaultdict(dict)
    padnets = {}

    def block(layer, n, shape, ident):
        require(ident, "Missing geometry ID")
        require(shape.is_valid and not shape.is_empty, "Invalid geometry")
        obs.append((layer, n, shape, ident))

    def disk(x, y, r):
        return g.Point(x, y).buffer(r / math.cos(math.pi / 256) + 0.012, quad_segs=64)

    def pad(q, k, n, x, y, layer, theta, locked):
        spec = q["defaultPad"]
        w = spec["width"]
        h = spec["height"]
        require(
            w > 0 and h > 0 and layer in (1, 2, 12) and not q.get("specialPad"),
            "Unsupported pad stack",
        )
        require(
            max(abs(q.get("padOffsetX") or 0), abs(q.get("padOffsetY") or 0)) < 0.05,
            "Offset pad unsupported",
        )
        is_round = spec["padType"] == "ELLIPSE" and w == h
        require(
            spec["padType"] in ("ELLIPSE", "RECT", "OVAL", "ROUND_RECT"),
            "Custom pad unsupported",
        )
        body = (
            disk(x, y, w / 2)
            if is_round
            else rotate(
                g.box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), theta, origin=(x, y)
            )
        )
        hole = q.get("hole") or {}
        if hole:
            require(
                (
                    layer in (1, 2)
                    and hole["width"] == hole["height"] == 0
                    and hole.get("holeType") == "ROUND"
                )
                or hole["width"] > 0
                and hole["height"] > 0
                and (
                    hole.get("holeType") != "ROUND" or hole["width"] == hole["height"]
                ),
                "Invalid hole dimensions",
            )
            require(hole.get("holeType") in ("ROUND", "SLOT"), "Unknown hole")
            body = body.union(disk(x, y, max(hole["width"], hole["height"]) / 2))
        block(layer, n, body, k)
        if (
            is_round
            and layer == 12
            and n
            and q.get("plated")
            and hole.get("holeType") == "ROUND"
            and not locked
            and 0 < hole["width"] < w
        ):
            targets.append((k, n, x, y, w / 2, "pad", layer))
        elif (
            rectangular
            and spec["padType"] == "RECT"
            and n
            and not locked
            and (
                (not hole and layer in (1, 2))
                or (
                    hole.get("holeType") == "ROUND"
                    and q.get("plated")
                    and layer == 12
                    and 0 < hole["width"] < min(w, h)
                )
            )
        ):
            rects[k] = (w, h, theta)
            targets.append((k, n, x, y, min(w, h) / 2, "rect", layer))

    for _, h, p in data:
        kind = h["type"]
        k = h.get("id")
        if k:
            require(k not in reserved, "Duplicate ID")
            reserved.add(k)
        table[kind].append((k, p))
        if kind == "ATTR":
            attrs[p["parentId"]][p["key"]] = p["value"]
        if kind == "PAD_NET":
            _, ref, _num, pid = json.loads(k)
            require((ref, pid) not in padnets, "Repeated pad net")
            padnets[ref, pid] = p.get("padNet") or ""
        if kind == "LAYER_PHYS":
            tag, layer = json.loads(k)
            require(
                tag == "LAYER_PHYS" and not 15 <= layer <= 46,
                "Unknown or inner physical layer",
            )
        if kind == "LAYER" and p.get("use") and 15 <= p["layerId"] <= 46:
            raise ValueError("Inner layer active")
        if kind == "TEARDROP" and not p:
            continue
        if kind in ("LINE", "VIA", "COMPONENT", "POLY", "PAD", "LAYER", "PAD_NET"):
            require(
                p and not h.get("deleted"),
                "Unsupported deleted atom; export a clean archive",
            )
        require(
            kind
            in {
                "DOCHEAD",
                "META",
                "PRIMITIVE",
                "CANVAS",
                "LAYER",
                "LAYER_PHYS",
                "ACTIVE_LAYER",
                "RULE_TEMPLATE",
                "RULE",
                "SILK_OPTS",
                "D3_ATTRIBUTE",
                "PREFERENCE",
                "PANELIZE",
                "NET",
                "PAD_NET",
                "COMPONENT",
                "ATTR",
                "FOOTPRINT_NET",
                "RULE_SELECTOR",
                "REGION",
                "POLY",
                "PAD",
                "STRING",
                "ELE_PLACEHOLDER",
                "LINE",
                "VIA",
                "OBJ",
                "TEXT",
                "IMAGE",
            },
            "Existing or unsupported board atom: " + kind,
        )
        if (
            kind == "STRING"
            and p.get("layerId") in (1, 2)
            and p.get("angle") == 0
            and not p.get("reverse")
            and not p.get("mirror")
            and p.get("origin") == "LEFT_BOTTOM"
            and len(str(p.get("text", "")).splitlines()) == 1
            and p.get("fontSize", 0) > 0
        ):
            # Text ink is font-dependent. Exclude the whole horizontal band, not an estimated text width.
            margin = (
                4 * p["fontSize"]
                + abs(p.get("strokeWidth", 0))
                + abs(p.get("expansion", 0))
            )
            block(
                p["layerId"],
                None,
                g.box(-1e8, p["y"] - margin, 1e8, p["y"] + margin),
                k,
            )
            continue
        if kind in ("STRING", "IMAGE", "OBJ", "ATTR", "TEXT") and p.get("layerId") in (
            1,
            2,
            12,
        ):
            raise ValueError("Copper graphics unsupported")
    outlines = []
    for _, p in table["POLY"]:
        if p["layerId"] == 11:
            pts = outline_points(p["path"])
            require(pts[0] == pts[-1], "Open outline")
            outlines.append(g.Polygon(pts))
        require(
            p["layerId"] not in (1, 2, 12), "Board-level copper graphics unsupported"
        )
    require(
        len(outlines) == 1 and outlines[0].is_valid,
        "Need a single valid closed board outline",
    )
    safe = outlines[0].buffer(-max(20, clearance) - 0.05)
    for k, p in table["REGION"]:
        require(p["path"], "Empty keepout")
        for item in p["path"]:
            require(
                len(item) == 7 and item[0] == "R" and item[5] == 0,
                "Only axis-aligned keepouts supported",
            )
            _, x, y, w, h, _, _ = item
            require(w > 0 and h > 0, "Invalid keepout")
            # Enclose both Y conventions and both faces, never clip the keepout.
            block(
                12,
                None,
                g.box(x, y - h, x + w, y + h).buffer(float(p.get("width", 0)) / 2),
                k,
            )
    for k, p in table["PAD"]:
        pad(
            p,
            k,
            p.get("netName"),
            p["centerX"],
            p["centerY"],
            p["layerId"],
            p.get("padAngle", 0),
            p.get("locked"),
        )
    for ref, c in table["COMPONENT"]:
        fp = attrs[ref].get("Footprint") or (c.get("attrs") or {}).get("Footprint")
        require(
            fp in fps and c["layerId"] in (1, 2),
            "Missing footprint or non-planar component",
        )
        flip = -1 if c["layerId"] == 2 else 1
        angle = c["angle"]
        a = math.radians(angle)

        def world(x, y, c=c, a=a, flip=flip):
            return (
                c["x"] + x * math.cos(a) - flip * y * math.sin(a),
                c["y"] + x * math.sin(a) + flip * y * math.cos(a),
            )

        for _, h, p in fps[fp]:
            kind = h["type"]
            l = p.get("layerId")
            if kind == "PAD":
                pid = h["id"]
                x, y = world(p["centerX"], p["centerY"])
                pad(
                    p,
                    ref + pid,
                    padnets.pop((ref, pid), ""),
                    x,
                    y,
                    3 - l if flip < 0 and l in (1, 2) else l,
                    angle + flip * p.get("padAngle", 0),
                    c.get("locked") or p.get("locked"),
                )
            elif l in (1, 2, 12, 11):
                if kind == "FILL" and l == 12 and p.get("path", [])[:1] == ["CIRCLE"]:
                    _, px, py, r = p["path"]
                    x, y = world(px, py)
                    block(
                        12, None, disk(x, y, r + p.get("width", 0) / 2), ref + h["id"]
                    )
                elif kind == "POLY":
                    # Two semicircles around a hole, treated conservatively as a closed obstacle.
                    arc = p["path"]
                    require(
                        len(arc) == 10
                        and arc[2:4] == ["ARC", 180]
                        and arc[6:8] == ["ARC", 180]
                        and arc[:2] == arc[-2:],
                        "Unsupported footprint outline",
                    )
                    x, y = world((arc[0] + arc[4]) / 2, (arc[1] + arc[5]) / 2)
                    block(
                        12,
                        None,
                        disk(x, y, (math.dist(arc[:2], arc[4:6]) + p["width"]) / 2),
                        ref + h["id"],
                    )
                elif kind in (
                    "LINE",
                    "ARC",
                    "FILL",
                    "REGION",
                    "OBJ",
                    "STRING",
                    "TEXT",
                    "IMAGE",
                    "VIA",
                    "POUR",
                ):
                    raise ValueError("Footprint copper or hole not covered")
    require(not padnets, "Orphan pad references")
    for k, p in table["VIA"]:
        n = p.get("netName")
        x = p["centerX"]
        y = p["centerY"]
        r = p["viaDiameter"] / 2
        require(
            p.get("viaType") == "NORMAL" and 0 < p["holeDiameter"] < 2 * r,
            "Unsupported via",
        )
        block(12, n, disk(x, y, r), k)
        if n and not p.get("locked"):
            targets.append((k, n, x, y, r, "via", 12))
    bypoint = defaultdict(list)
    for k, p in table["LINE"]:
        n = p["netName"]
        z = p["layerId"]
        w = p["width"]
        require(z in (1, 2) and w > 0, "Not a two-layer trace")
        u = p["startX"], p["startY"]
        v = p["endX"], p["endY"]
        require(math.dist(u, v) > 0, "Zero-length trace")
        block(
            z,
            n,
            g.LineString([u, v]).buffer(
                w / (2 * math.cos(math.pi / 256)) + 0.012, quad_segs=64
            ),
            k,
        )
        for pt, other in ((u, v), (v, u)):
            bypoint[z, n, round(pt[0]), round(pt[1])].append(
                (pt, other, k, w, p.get("locked"))
            )
    require(len(obs) <= 25000, "Board exceeds preview limit")
    frequency = Counter(o[3] for o in obs)
    require(all(frequency[o[3]] == 1 for o in obs if o[1]), "Geometry ID collision")
    tree = g.STRtree([v[2] for v in obs])
    results = []
    added = []
    for pid, n, x, y, r, kind, face in targets:
        if nets and n not in nets:
            continue
        for z in (1, 2):
            if face not in (12, z):
                continue
            ends = [
                t
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
                for t in bypoint.get((z, n, round(x) + dx, round(y) + dy), ())
                if math.dist(t[0], (x, y)) < 0.05
            ]
            if not ends:
                continue
            if len(ends) != 1:
                skips["multiple"] += 1
                continue
            _start, end, lid, w, locked = ends[0]
            length = math.dist(end, (x, y))
            if locked or w > 1.30 * r or length < 2.25 * r + w / 2:
                skips["locked_wide_short"] += 1
                continue
            ux, uy = (end[0] - x) / length, (end[1] - y) / length
            if pid in rects:
                pts = rectangular_taper(x, y, ux, uy, w, rects[pid])
                if not pts or max(math.dist(q, (x, y)) for q in pts) + w / 2 > length:
                    skips["off_axis_or_short"] += 1
                    continue
            else:
                pts = taper(x, y, ux, uy, r, w)
            poly = g.Polygon(pts)
            if not poly.is_valid or not safe.contains(poly):
                skips["edge"] += 1
                continue
            clipped = False
            for j in tree.query(g.box(*poly.bounds).buffer(clearance + 0.1)):
                layer, m, shape, ident = obs[j]
                if layer not in (z, 12) or ident in (lid, pid):
                    continue
                if poly.distance(shape) < (clearance + 0.1 if m != n else 0.01):
                    clipped = True
                    break
            if clipped or any(
                z == layer
                and poly.distance(shape) < (clearance + 0.1 if m != n else 0.01)
                for layer, m, shape in added
            ):
                skips["spacing"] += 1
                continue
            added.append((z, n, poly))
            obj = {
                "partitionId": "",
                "groupId": 0,
                "locked": False,
                "netName": n,
                "layerId": z,
                "path": [*pts[0], "L", *[v for pt in pts[1:] + pts[:1] for v in pt]],
                "refs": [lid, pid],
            }
            ident = digest(encode([uid, obj]).encode())[:16]
            require(ident not in reserved, "ID collision")
            reserved.add(ident)
            results.append({"id": ident, "target": kind, "data": obj})
    return results, dict(skips)


def process(
    path, output=None, board=None, clearance=8, nets=(), undo=None, rectangular=False
):
    path = Path(path)
    require(
        math.isfinite(clearance) and clearance >= 8,
        "Minimum requested clearance is 8 mil",
    )
    require(path.stat().st_size <= 96 * 1024**2, "Input too large")
    initial = digest(path.read_bytes())
    uid, data, fps, src, pack = load_board(path, board)
    idx, h, doc = data[0]
    end = data[-1][0]
    old = digest(path.read_bytes())
    require(old == initial, "Input changed while reading")
    if undo:
        require(not nets and not rectangular, "Undo does not accept net filtering")
        log = json.loads(Path(undo).read_text(encoding="utf8"))
        require(
            log["mode"] == "add"
            and log["board"] == uid
            and log["output_sha256"] == old,
            "Modified or wrong input. Recheck the edited board separately",
        )
        features = log["features"]
        skipped = {}
        found = {i: p for i, head, p in data if head["type"] == "TEARDROP" and p}
        expected = {q["id"]: q["data"] for q in features}
        require(
            len(found) == len(expected) > 0
            and all(
                expected.get(data_h["id"]) == p for i, data_h, p in data if i in found
            ),
            "Teardrop list mismatch",
        )
        for i in found:
            src[i] = ""
        require(
            record(log["original_header"])[1] == doc
            and len(log["original_header"].splitlines()) == 1
            and record(log["original_header"])[0]["type"] == "DOCHEAD",
            "Bad header",
        )
        src[idx] = log["original_header"]
        if log.get("tail_added"):
            prev = min(found) - 1
            require(
                log["tail_added"] in ("|\n", "|\r\n", "\n", "\r\n"), "Bad delimiter"
            )
            src[prev] = src[prev].removesuffix(log["tail_added"])
    else:
        features, skipped = plan(uid, data, fps, clearance, nets, rectangular)
    report = {
        "mode": "remove" if undo else "add",
        "board": uid,
        "original_header": src[idx],
        "input_sha256": old,
        "clearance_mil": clearance,
        "skipped": skipped,
        "features": features,
        "count": len(features),
    }
    if output:
        require(
            undo
            or not nets
            or all(any(f["data"]["netName"] == n for f in features) for n in nets),
            "Requested net missing or no eligible junctions on that net",
        )
        out = Path(output)
        logpath = out.with_suffix(out.suffix + ".tears.json")
        require(
            not out.exists()
            and not logpath.exists()
            and out.suffix.lower() == path.suffix.lower(),
            "Choose a fresh file of the same type",
        )
        require(features, "No eligible junctions")
        if not undo:
            eol = "\r\n" if src[idx].endswith("\r\n") else "\n"
            t = max(head.get("ticket", 0) for i, head, p in data)
            records = []
            for q in features:
                t += 1
                records.append(
                    encode({"type": "TEARDROP", "ticket": t, "id": q["id"]})
                    + "||"
                    + encode(q["data"])
                    + "|"
                    + eol
                )
            src[idx] = encode(dict(h, ticket=t + 1)) + "||" + encode(doc) + "|" + eol
            if not src[end].endswith("\n"):
                suffix = (
                    ""
                    if (src[end].endswith("|") and not src[end].endswith("||"))
                    or src[end].endswith("|||")
                    else "|"
                ) + eol
                report["tail_added"] = suffix
                src[end] += suffix
            src[end + 1 : end + 1] = records
        require(
            not any(
                p.suffix.lower() == ".eprj3"
                for parent in out.resolve().parents
                for p in parent.glob("*")
            ),
            "Write outside the live project tree",
        )
        require(digest(path.read_bytes()) == old, "Input changed while planning")
        payload = pack()
        report["output_sha256"] = digest(payload)
        with out.open("xb") as f:
            f.write(payload)
        with logpath.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("--out", type=Path, help="fresh path, omitted for preview")
    ap.add_argument("--board", help="PCB UUID for multi-PCB archive")
    ap.add_argument(
        "--rectangular",
        action="store_true",
        help="also consider orthogonal exits on rectangular pads",
    )
    group = ap.add_mutually_exclusive_group()
    group.add_argument(
        "--net", action="append", default=[], help="repeat to select reviewed networks"
    )
    group.add_argument(
        "--all-nets",
        action="store_true",
        help="explicitly include every eligible network",
    )
    ap.add_argument(
        "--clearance",
        type=float,
        default=8,
        help="mil, set to project minimum or higher",
    )
    ap.add_argument(
        "--undo", type=Path, help="original manifest for an unchanged generated copy"
    )
    a = ap.parse_args()
    if a.undo and a.all_nets:
        ap.error("Undo cannot select networks")
    if a.out and not (a.net or a.all_nets or a.undo):
        ap.error(
            "Preview first. Use --net NAME or explicitly --all-nets to write a new copy"
        )
    try:
        r = process(a.source, a.out, a.board, a.clearance, a.net, a.undo, a.rectangular)
        print(
            encode(
                {k: v for k, v in r.items() if k not in ("features", "original_header")}
            )
        )
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OSError,
        ImportError,
        BadZipFile,
        RuntimeError,
        AttributeError,
        OverflowError,
    ) as exc:
        sys.exit("Stopped: " + str(exc))


if __name__ == "__main__":
    main()

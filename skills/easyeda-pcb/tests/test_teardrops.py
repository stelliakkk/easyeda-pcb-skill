"""Synthetic V3 records. No editor needed."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import teardrops as td


def atom(typ, ident, **obj):
    return (
        td.encode({"type": typ, "ticket": 1, "id": ident})
        + "||"
        + td.encode(obj)
        + "|\n"
    )


def board(extra="", layer=1):
    return (
        atom("DOCHEAD", "header", docType="PCB", uuid="sample")
        + atom(
            "POLY",
            "frame",
            layerId=11,
            path=[0, 0, "L", 600, 0, 600, 500, 0, 500, 0, 0],
        )
        + atom(
            "VIA",
            "v",
            centerX=200,
            centerY=200,
            netName="N",
            viaDiameter=36,
            holeDiameter=16,
            viaType="NORMAL",
        )
        + atom(
            "LINE",
            "l",
            startX=200,
            startY=200,
            endX=400,
            endY=200,
            width=10,
            layerId=layer,
            netName="N",
        )
        + extra
    )


@unittest.skipUnless(
    importlib.util.find_spec("shapely"), "Install shapely 2 for this optional tool"
)
class TestDrops(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.p = self.root / "p.epcb2"
        self.q = self.root / "q.epcb2"
        self.log = self.root / "q.epcb2.tears.json"
        self.u = self.root / "u.epcb2"
        self.fill(board())

    def fill(self, text):
        self.p.write_bytes(text.encode())

    def test_late_dochead(self):
        other = (
            board()
            .replace("sample", "other")
            .replace(
                '{"type":"DOCHEAD"', '{"prefix":"' + ("x" * 200) + '","type":"DOCHEAD"'
            )
        )
        self.fill(board() + other)
        td.process(self.p, self.q, board="sample")
        self.assertTrue(self.q.read_bytes().endswith(other.encode()))
        td.process(self.q, self.u, board="sample", undo=self.log)
        self.assertEqual(self.u.read_bytes(), self.p.read_bytes())

    def test_preview(self):
        self.assertEqual(td.process(self.p)["count"], 1)
        self.assertEqual(td.process(self.p, nets=["X"])["count"], 0)
        self.assertEqual(list(self.root.iterdir()), [self.p])

    def test_undo(self):
        self.fill(board(layer=2).rstrip("|\n").replace("\n", "\r\n"))
        a = td.process(self.p, self.q)
        self.assertEqual(a["features"][0]["data"]["layerId"], 2)
        td.process(self.q, self.u, undo=self.log)
        self.assertEqual(self.p.read_bytes(), self.u.read_bytes())

    def test_archive(self):
        a = self.root / "one.epro2"
        b = self.root / "two.epro2"
        with ZipFile(a, "w") as f:
            f.writestr("project.epru", board())
            f.writestr("assets/aux.txt", "keep")
        td.process(a, b)
        with ZipFile(b) as f:
            self.assertEqual(f.read("assets/aux.txt"), b"keep")
            self.assertEqual(f.read("project.epru").count(b'"TEARDROP"'), 1)

    def test_reject_ambiguous(self):
        self.fill(board() + board().replace("sample", "other"))
        with self.assertRaises(ValueError):
            td.process(self.p)
        self.assertEqual(td.process(self.p, board="other")["count"], 1)

    def test_existing_or_stale(self):
        td.process(self.p, self.q)
        with self.assertRaises(ValueError):
            td.process(self.p, self.q)
        with self.assertRaises(ValueError):
            td.process(self.q)
        self.q.write_bytes(self.q.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            td.process(self.q, self.u, undo=self.log)
        self.assertFalse(self.u.exists())

    def test_no_live_output(self):
        (self.root / "live.eprj3").write_text("{}")
        with self.assertRaises(ValueError):
            td.process(self.p, self.q)
        self.assertFalse(self.q.exists())

    def test_spacing_and_branches(self):
        for x, y in [(221, 214), (200, 200)]:
            self.fill(
                board(
                    atom(
                        "LINE",
                        "q",
                        startX=x,
                        startY=y,
                        endX=x,
                        endY=350,
                        width=10,
                        layerId=1,
                        netName="N" if y == 200 else "Y",
                    )
                )
            )
            self.assertEqual(td.process(self.p)["count"], 0)

    def test_skips(self):
        for text in [
            board().replace('"width":10', '"width":35'),
            board().replace('"endX":400', '"endX":215'),
            board().replace('"width":10', '"locked":true,"width":10'),
        ]:
            self.fill(text)
            self.assertEqual(td.process(self.p)["count"], 0)

    def test_unsupported(self):
        for extra in [
            atom("LAYER", "i", use=True, layerId=15),
            atom("POUR", "p"),
            atom("ARC", "a"),
            atom("UNKNOWN", "bad"),
        ]:
            self.fill(board(extra))
            with self.assertRaises(ValueError):
                td.process(self.p)

    def test_component_round(self):
        fp = atom("DOCHEAD", "f", docType="FOOTPRINT", uuid="pack") + atom(
            "PAD",
            "pad",
            num="1",
            centerX=0,
            centerY=50,
            layerId=12,
            plated=True,
            defaultPad={"padType": "ELLIPSE", "width": 60, "height": 60},
            hole={"holeType": "ROUND", "width": 30, "height": 30},
        )
        body = atom(
            "COMPONENT",
            "c",
            layerId=2,
            x=400,
            y=250,
            angle=0,
            attrs={"Footprint": "pack"},
        )
        body += atom("PAD_NET", json.dumps(["PAD_NET", "c", "1", "pad"]), padNet="N")
        self.fill(fp + board(body))
        r = td.process(self.p)
        self.assertEqual(r["count"], 2)
        self.assertIn(["l", "cpad"], [q["data"]["refs"] for q in r["features"]])

    def test_rect(self):
        for layer, hole in [
            (1, None),
            (12, dict(holeType="ROUND", width=16, height=16)),
        ]:
            pad = atom(
                "PAD",
                "square",
                centerX=400,
                centerY=200,
                netName="N",
                layerId=layer,
                defaultPad=dict(padType="RECT", width=56, height=40),
                hole=hole,
                plated=True,
                padAngle=90,
            )
            self.fill(board(pad))
            self.assertEqual(td.process(self.p)["count"], 1)
            r = td.process(self.p, rectangular=True)
            self.assertEqual(r["count"], 2)
            self.assertIn("rect", [v["target"] for v in r["features"]])
            self.fill(board(pad.replace('"padAngle":90', '"padAngle":45')))
            self.assertEqual(td.process(self.p, rectangular=True)["count"], 1)

    def test_slot_and_keepout(self):
        for obstacle in (
            atom(
                "PAD",
                "slot",
                centerX=230,
                centerY=225,
                netName="P",
                layerId=12,
                plated=True,
                defaultPad=dict(padType="RECT", width=12, height=12),
                hole=dict(holeType="SLOT", width=50, height=10),
            ),
            atom("REGION", "no", path=[["R", 228, 210, 5, 20, 0, 0]]),
            atom(
                "STRING",
                "txt",
                layerId=1,
                origin="LEFT_BOTTOM",
                angle=0,
                text="LABEL",
                fontSize=20,
                y=202,
            ),
        ):
            self.fill(board(obstacle))
            self.assertEqual(td.process(self.p, rectangular=True)["count"], 0)

    def test_reject_invalid_shapes(self):
        for obj in (
            atom("LAYER_PHYS", '["LAYER_PHYS",16]', thickness=1),
            atom("REGION", "x", path=[["R", 228, 210, 5, 20, 25, 0]]),
            atom("POURED", "c", layerId=1),
            atom("STRING", "t", layerId=1),
        ):
            self.fill(board(obj))
            with self.assertRaises(ValueError):
                td.process(self.p)

    def test_arc(self):
        points = td.outline_points([0, 0, "ARC", 180, 100, 0, "L", 0, 0])
        self.assertGreater(len(points), 20)
        self.assertAlmostEqual(min(y for _, y in points), -50, delta=0.021)
        with self.assertRaises(ValueError):
            td.outline_points([0, 0, "ARC", 181, 50, 0])

    def test_reject_partial_selection(self):
        with self.assertRaises(ValueError):
            td.process(self.p, self.q, nets=["N", "missing"])
        self.assertFalse(self.q.exists())

    def test_never_overwrite(self):
        for f in (self.q, self.log):
            f.write_bytes(b"existing")
            with self.assertRaises(ValueError):
                td.process(self.p, self.q)
            self.assertEqual(f.read_bytes(), b"existing")
            f.unlink()

    def test_archive_traversal(self):
        a = self.root / "unsafe.epro2"
        with ZipFile(a, "w") as z:
            z.writestr("../project.epru", board())
        with self.assertRaises(ValueError):
            td.process(a)

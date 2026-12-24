"""Synthetic regression cases for offline PCB review."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check
import connectivity as cu
import journal
import snap

import capabilities
import idmatch


def trace(x, y, z=1, net="A"):
    return dict(x1=0, y1=0, x2=x, y2=y, layer=z, net=net, width=6)


def pad(**kw):
    p = dict(
        x=50,
        y=20,
        w=80,
        h=60,
        shape="rect",
        net="A",
        hole=30,
        plated=True,
        layers=[1, 2],
        rotation=90,
    )
    return cu.make(dict(p, **kw), "pad", "J.1", [1, 2])


class Review(unittest.TestCase):
    def test_rectangle(self):
        p = pad()
        self.assertEqual(p.hole_center, (50, 20))
        self.assertEqual(p.annulus_diameter, 60)
        dot = lambda x: cu.Copper("end", "trace", "A", {1}, [[(x, 20)]], 3)
        self.assertAlmostEqual(p.distance(dot(50), check._seg_seg_dist), 12)
        self.assertLessEqual(p.distance(dot(71), check._seg_seg_dist), 0)
        self.assertAlmostEqual(p.distance(dot(90), check._seg_seg_dist), 7)
        hit = check._anchor_index(
            dict(board=dict(layer_ids=[1, 2])),
            [
                dict(
                    pads=[
                        dict(
                            x=50,
                            y=20,
                            w=80,
                            h=60,
                            shape="rect",
                            net="A",
                            hole=30,
                            plated=True,
                            layers=[1, 2],
                        )
                    ]
                )
            ],
            [],
        )
        self.assertTrue(hit("A", 1, 50, 20, 5))

    def test_reject(self):
        for kw in (
            dict(hole=60),
            dict(hole_type="slot"),
            dict(holeOffsetX=1),
            dict(layers=[1]),
            dict(plated=False),
            dict(shape="oval"),
        ):
            with self.assertRaises(ValueError):
                pad(**kw)

    def test_junctions(self):
        pair = [trace(60, 0), trace(0, 80)]
        self.assertFalse(check._junctions(pair, []))
        for t in (trace(-60, 0, 2), trace(-60, 0, net="B"), trace(-50, 10)):
            self.assertFalse(check._junctions(pair + [t], []))
        tee = pair + [trace(-60, 0)]
        self.assertIn("RT-JUNCTION", check._junctions(tee, []).values())
        self.assertIn("RT-CROSS", check._junctions(tee + [trace(0, -80)], []).values())
        self.assertIn(
            "RT-PAD-EXIT",
            check._junctions(
                pair,
                [
                    dict(
                        pads=[
                            dict(x=0, y=0, w=30, h=30, net="A", layer=1, shape="rect")
                        ]
                    )
                ],
            ).values(),
        )

    def test_role(self):
        for role, missing in (
            ("bulk", True),
            ("dual", False),
            ("decoupling", False),
            ("timing", True),
            ("typo", True),
        ):
            comps = snap.norm_components(
                [
                    dict(
                        designator=k,
                        x=x,
                        y=500,
                        w=30,
                        h=30,
                        layer=1,
                        pads=[dict(x=x, y=500, net="VIN"), dict(x=x, y=525, net="GND")],
                        capacitor_role=role,
                    )
                    for k, x in (("U1", 500), ("C1", 550))
                ]
            )
            rep = check.Report()
            check.check_board(
                dict(
                    board=dict(width_mil=1000, height_mil=1000, copper_layers=2),
                    components=comps,
                ),
                check.load_constraints(),
                rep,
            )
            self.assertEqual(any(r["rule"] == "PDN-PIN" for r in rep.items), missing)

    def test_ids(self):
        a = [1, 2, 5, 6, 1, 10]
        b = [5, 6, 1, 2, 1, 10]
        self.assertEqual(journal.match_ids({"a": a}, {"b": b}), ({"a": "b"}, []))
        self.assertEqual(journal.match_ids({"a": a}, {"b": b, "c": a}), ({}, ["a"]))
        for change in (a[:5] + [12], a[:4] + [2, 10], [0] + a[1:], a[:5]):
            self.assertFalse(journal.same_trace(a, change))
        items, stats = journal.reconcile(
            dict(baseline={"N": {"a": a}}), {"N": {"b": b}}
        )
        self.assertEqual(stats["remapped"], 1)
        self.assertTrue(all(i["severity"] == "INFO" for i in items))
        self.assertEqual(
            idmatch.compare({"N": {"a": a}}, {"N": {"b": b}, "Q": {"a": a}})[0][
                "state"
            ],
            "UNKNOWN",
        )

    def test_doc_mismatch(self):
        name = "SYS_FileManager.getDocumentSource"
        self.assertEqual(
            capabilities.assess(name, dict(params=[], returns=dict(type="string")))[
                "status"
            ],
            "DOC_MATCH",
        )
        self.assertEqual(
            capabilities.assess(name, dict(params=[], returns=dict(type="File")))[
                "status"
            ],
            "REVIEW",
        )
        with patch("capabilities.subprocess.run", side_effect=OSError):
            self.assertTrue(
                all(
                    row["status"] == "UNKNOWN"
                    for row in capabilities.probe("absent").values()
                )
            )

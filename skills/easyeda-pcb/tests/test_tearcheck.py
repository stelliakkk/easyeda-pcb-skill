"""Synthetic EasyEDA-style Gerber, no source designs."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tearcheck as tc

HEAD = "%FSLAX45Y45*%\n%MOMM*%\n%ADD10C,0.4*%\nG54D10*\n"
BODY = """G04 TearDrop Start*
G36*
G01X2540Y0D02*
G01X0Y0D01*
G01X0Y2540D01*
G01X2540Y0D01*
G37*
G04 TearDrop End*
"""
END = "G01X1Y1D03*\nM02*\n"


class TestGerber(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.file = self.root / "new.zip"
        self.before = self.root / "old.zip"
        self.log = self.root / "log.json"
        self.log.write_text(
            json.dumps(
                dict(
                    mode="add",
                    count=1,
                    features=[
                        dict(
                            id="A",
                            data=dict(layerId=1, path=[0, 0, "L", 1, 0, 0, 1, 0, 0]),
                        )
                    ],
                )
            )
        )
        self.write(self.before, "")
        self.write(self.file, BODY)

    def write(self, path, body, head=HEAD, end=END, reverse=False):
        with ZipFile(path, "w") as z:
            for i, n in enumerate(tc.LAYERS):
                z.writestr(n, head + (body if i == int(reverse) else "") + end)

    def verify(self):
        return tc.verify(self.log, self.file, self.before)

    def test_verified(self):
        self.assertTrue(self.verify()["other_commands_equal"])
        self.assertIsNone(tc.verify(self.log, self.file)["other_commands_equal"])

    def test_wrong_layer(self):
        self.write(self.file, BODY, reverse=True)
        with self.assertRaises(ValueError):
            self.verify()

    def test_changed(self):
        for body in (
            "",
            BODY + BODY,
            BODY.replace("2540", "2550"),
            BODY.replace("G37*", ""),
            BODY.replace("D01", "D02"),
        ):
            self.write(self.file, body)
            with self.assertRaises(ValueError):
                self.verify()

    def test_units_polarity(self):
        for head in (
            HEAD.replace("MM", "IN"),
            HEAD + "%LPC*%\n",
            HEAD.replace("45", "46"),
        ):
            self.write(self.file, BODY, head=head)
            with self.assertRaises(ValueError):
                self.verify()

    def test_unrelated_change(self):
        for head in (HEAD.replace("0.4", "0.6"), HEAD + "D11*\n"):
            self.write(self.file, BODY, head=head)
            with self.assertRaises(ValueError):
                self.verify()

    def test_native(self):
        data = dict(
            drc=[dict(list=[dict(errorType="open"), dict(errorType="open")])],
            rat=dict(items=[], hasMore=False),
        )
        self.log.write_text(json.dumps(data))
        self.assertEqual(tc.native_counts(self.log)["drc"], 2)
        for invalid in (
            dict(data, drc=True),
            dict(data, rat=dict(items=[], hasMore=True)),
            dict(data, drc=[{}]),
        ):
            self.log.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                tc.native_counts(self.log)

    def test_missing_layer(self):
        with ZipFile(self.file, "w") as z:
            z.writestr(tc.LAYERS[0], HEAD + BODY + END)
        with self.assertRaises(ValueError):
            self.verify()

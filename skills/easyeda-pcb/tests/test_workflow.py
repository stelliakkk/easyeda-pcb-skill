"""Regression boundaries for planning, path extraction and offline reuse."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import check
import plan


def sample():
    return json.loads((ROOT/"examples/pair.json").read_text(encoding="utf8"))


class Workflow(unittest.TestCase):
    def test_mechanics(self):
        spec = json.loads((ROOT/"assets/plan.example.json").read_text(encoding="utf8"))
        out = plan.build_plan(spec)
        self.assertEqual(out["summary"]["count"],26)
        j = next(p for p in out["components"] if p["designator"]=="J1")
        self.assertAlmostEqual(j["x"]*.0254,6)
        spec["anchors"].append(dict(spec["anchors"][0],designator="J_CONFLICT"))
        with self.assertRaisesRegex(ValueError,"冲突"):
            plan.build_plan(spec)

    def test_path_and_void(self):
        import highspeed
        s = sample()
        def review():
            r = check.Report()
            result = highspeed.review(s,s["high_speed"],r,check._pt_seg_dist,check._seg_seg_dist)
            return result,{i["rule"] for i in r.items if i["severity"]!="INFO"}
        result,issues = review()
        self.assertFalse(issues)
        self.assertAlmostEqual(result["D"]["paths"]["P"]["total_mm"],2.54)
        s["pours"][0]["voids"]=[[[45,7],[55,7],[55,13],[45,13]]]
        s["high_speed"]["groups"]["D"]["min_gap_mil"]=7
        self.assertEqual(review()[1],{"HS-PLANE","HS-GAP"})

    def test_reuse_only_identical_inputs(self):
        with TemporaryDirectory() as tmp, patch("builtins.print"), patch.object(check,"evaluate",wraps=check.evaluate) as run:
            p = Path(tmp)/"in.json"
            args = [str(p),"--hs-only","--group","D","--reuse","--report",str(p.with_name("report.json")),"--require-known"]
            s=sample()
            p.write_text(json.dumps(s))
            self.assertEqual(check.main(args),0)
            self.assertEqual(check.main(args),0)
            self.assertEqual(run.call_count,1)
            s["traces"][0]["x2"]=70
            p.write_text(json.dumps(s))
            self.assertEqual(check.main(args),2)
            self.assertEqual(run.call_count,2)
            with patch("sys.stderr"), self.assertRaises(SystemExit) as error:
                check.main([str(p),"--gate","--reuse","--report",args[-2]])
            self.assertEqual(error.exception.code,2)

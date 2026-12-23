"""Simulate channel discovery. No client, serial numbers or network needed."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import doctor
import probe


def connected(doc="D", parent="P"):
    return dict(state="connected", target=dict(project="P", parent=parent, document=doc, type=3))


def invoke(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = probe.main(list(args))
    return code, json.loads(out.getvalue())


class Channels(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for key in ("EASYEDA_CLI_PATH", "EASYEDA_ALLOW_PLUGIN", "EASYEDA_CONNECTION_MODE"):
            os.environ.pop(key, None)
        for name in ("probe_cli", "probe_plugin"):
            tool = patch.object(probe, name, return_value=connected())
            setattr(self, name, tool.start())
            self.addCleanup(tool.stop)

    def test_default_cli_only(self):
        code, result = invoke()
        self.assertEqual((code, result["selected"]), (0, "cli"))
        self.probe_plugin.assert_not_called()

    def test_absent_cli_no_port_scan(self):
        self.probe_cli.return_value = dict(state="no-client")
        self.assertEqual(invoke()[0], 1)
        self.probe_plugin.assert_not_called()

    def test_optional_fallback(self):
        self.probe_cli.return_value = dict(state="no-client")
        self.assertEqual(invoke("--allow-plugin")[1]["selected"], "plugin")
        self.assertEqual(invoke("--allow-plugin", "--session", "target")[0], 1)
        self.probe_plugin.assert_called_once()

    def test_user_channel(self):
        os.environ["EASYEDA_CONNECTION_MODE"] = "plugin"
        self.assertEqual(invoke()[1]["selected"], "plugin")
        self.probe_cli.assert_not_called()
        self.assertEqual(invoke("--via", "cli")[1]["selected"], "cli")

    def test_do_not_fallback_on_ambiguity(self):
        for state in ("select-session", "multiple-clients", "no-match"):
            self.probe_cli.return_value = dict(state=state)
            self.assertEqual(invoke("--allow-plugin")[0], 1)
        self.probe_cli.side_effect = TimeoutError("simulated")
        self.assertEqual(invoke("--allow-plugin")[0], 1)
        self.probe_plugin.assert_not_called()

    def test_explicit_both(self):
        self.assertEqual(invoke("--via","both")[1]["comparison"], "same-document")
        self.probe_plugin.return_value = connected("other")
        self.assertEqual(invoke("--via","both")[0], 1)
        self.probe_plugin.return_value = dict(state="no-bridge")
        self.assertEqual(invoke("--via","both")[1]["comparison"], "unverified")

    def test_bad_parent(self):
        self.probe_cli.return_value = connected(parent="other")
        self.assertEqual(invoke()[0], 1)

    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            probe.cli_paths("./unknown.exe")

    def test_cli_explicit(self):
        self.assertEqual(probe.cli_paths(sys.executable), [str(Path(sys.executable))])

    def test_invalid_settings(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (("--window","w"), ("--via","plugin","--session","s")):
                with self.assertRaises(SystemExit):
                    invoke(*args)
            os.environ["EASYEDA_CONNECTION_MODE"] = "bogus"
            with self.assertRaises(SystemExit):
                invoke()

    def test_missing_indicator(self):
        actual = Path.read_text

        def missing(path, *args, **kwargs):
            if path.name == "open.json":
                raise FileNotFoundError
            return actual(path, *args, **kwargs)

        with patch.object(Path,"read_text",missing), patch.object(probe,"cli_paths",return_value=[]):
            report = doctor.diagnose()
            self.assertEqual(report["offline"],"CHECK")
            self.assertIn("examples/indicator/open.json",report["issues"])

    def test_offline(self):
        with patch.object(probe,"cli_paths",return_value=[]), patch("shutil.which",return_value=None):
            report = doctor.diagnose()
            self.assertEqual(report["offline"], "READY")
            self.assertFalse(report["node_optional"])
            self.assertTrue(doctor.diagnose(ROOT / "missing")["issues"])
        self.probe_plugin.assert_not_called()


class Protocol(unittest.TestCase):
    def test_real_cli_parser(self):
        sessions = [{"sessionId":v, "status":"alive"} for v in ("A","B")]
        def reply(value):
            return probe.subprocess.CompletedProcess([], 0, json.dumps({"ok":True,"value":value}).encode())
        with patch.object(probe,"cli_paths",return_value=["fake"]), patch.object(
                probe.subprocess,"run",side_effect=[reply(sessions),reply(sessions),reply(connected()["target"])]) as run:
            self.assertEqual(invoke("--via","cli")[1]["cli"]["state"], "select-session")
            self.assertEqual(invoke("--via","cli","--session","B")[0],0)
            self.assertIn("B",run.call_args.args[0])

    def test_numeric_window(self):
        responses=[dict(service="easyeda-bridge"), dict(windows=[dict(windowId=8,connected=True)]),
                   dict(success=True,result=connected()["target"])]
        with patch.object(probe,"request",side_effect=responses) as request:
            self.assertEqual(invoke("--via","plugin","--port","49620","--window","8")[0],0)
            self.assertEqual(request.call_args.args[2]["windowId"],8)

    def test_optional_gateway(self):
        def request(port,path,payload=None):
            self.assertEqual(port,49620)
            if path == "/health":
                return dict(service="easyeda-bridge")
            if path == "/eda-windows":
                return dict(windows=[dict(windowId=w,connected=True) for w in ("A","B")])
            self.assertEqual(path,"/execute")
            self.assertEqual(payload, dict(windowId="B",code=probe.QUERY))
            return dict(success=True,result=connected()["target"])
        with patch.object(probe,"request",side_effect=request):
            self.assertEqual(invoke("--via","plugin","--port","49620")[0],1)
            self.assertEqual(invoke("--via","plugin","--port","49620","--window","B")[0],0)


if __name__ == "__main__":
    unittest.main()

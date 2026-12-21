import ast
import json
import tempfile
import unittest
from pathlib import Path

from jizai_model_observer.core import Cursor, Observer
from jizai_model_observer.mcp import rpc
from jizai_model_observer.plugin import ModelSignalSource, Plugin
from jizaihou.core.kernel import JizaiKernel
from jizaihou.signal.sources import LiveSignalSession


def demo(q):
    return {"status": "ok", "count": 7, "date": q.day.isoformat()}


class CoreTests(unittest.TestCase):
    def test_empty_register_remove_and_fault_isolation(self):
        obs = Observer()
        self.assertEqual(obs.read()["sources"], {})
        obs.add("demo", demo)

        def broken(q):
            raise RuntimeError("never return private paths")

        obs.add("broken", broken)
        data = obs.read(date="2026-12-20")
        self.assertEqual(data["sources"]["demo"]["date"], "2026-12-20")
        self.assertEqual(data["sources"]["broken"]["status"], "unavailable")
        self.assertNotIn("private paths", json.dumps(data))
        obs.remove("broken")
        obs.remove("demo")
        self.assertEqual(obs.read()["sources"], {})
        for args in ({"source": "../file"}, {"limit": True}, {"limit": 0}, {"date": "bad"}):
            with self.assertRaises(ValueError):
                obs.read(**args)

    def test_real_kernel_and_signal_session(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            JizaiKernel(home=tmp, auto_load_plugins=False, env={}) as kernel,
        ):
            obs = Observer({"demo": demo})
            kernel.register_plugin(Plugin(obs))
            self.assertEqual(kernel.commands.dispatch("model_snapshot")["sources"]["demo"]["count"], 7)
            with LiveSignalSession(extra_sources=[ModelSignalSource(obs)]) as session:
                status = session.poll(0).capabilities["optional"]["source:0"]
                self.assertEqual(status["status"], "ok")
            kernel.unload_plugin("model_observer")
            self.assertIsNone(kernel.commands.get("model_snapshot"))

    def test_no_reverse_dependencies(self):
        root = Path(__file__).parents[1] / "jizai_model_observer"
        for py in root.glob("*.py"):
            source = py.read_text("utf-8").lower()
            self.assertNotIn("orion_private", source)
            self.assertNotIn("c:\\users", source)
            if py.name == "core.py":
                for node in ast.walk(ast.parse(py.read_text("utf-8"))):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        self.assertNotIn("codex", ast.unparse(node))

    def test_cursor_reset_fragment_and_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.log"
            p.write_bytes(b"a\nb")
            c = Cursor()
            calls = []

            def parse(s):
                calls.append(s)
                return s.decode()

            self.assertEqual(c.read(p, parse), ["a"])
            self.assertEqual(c.read(p, parse), ["a"])
            with p.open("ab") as f:
                f.write(b"c\n")
            self.assertEqual(c.read(p, parse), ["a", "bc"])
            self.assertEqual(len(calls), 2)
            p.write_bytes(b"overwritten\n")
            self.assertEqual(c.read(p, parse), ["overwritten"])
            p.rename(p.with_suffix(".old"))
            p.write_bytes(b"x\n")
            self.assertEqual(c.read(p, parse), ["x"])

    def test_rpc_read_only(self):
        obs = Observer({"demo": demo})

        def send(method, **params):
            return rpc(obs, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})

        tools = send("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["jizai_model_snapshot"])
        self.assertTrue(tools[0]["annotations"]["readOnlyHint"])
        for method in ("jizai_act", "unknown_tool"):
            self.assertIn("error", send("tools/call", name=method))
        self.assertIn(
            "error", send("tools/call", name=tools[0]["name"], arguments={"path": "elsewhere"})
        )
        self.assertIn("error", send("tools/call", name=tools[0]["name"], arguments={"date": None}))
        self.assertIn("demo", send("tools/call", name=tools[0]["name"])["result"]["content"][0]["text"])

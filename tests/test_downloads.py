"""Check the actual downloads using only Python's standard library."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "downloads"
TOOLS = {
    "public": ("models", "context", "queue", "privacy"),
    "fingerprint": ("fingerprint",),
}


class DownloadTests(unittest.TestCase):
    def test_checksums_and_archives(self):
        lines = (DOWNLOADS / "SHA256SUMS").read_text("ascii").splitlines()
        expected = {name: digest for digest, name in (line.split() for line in lines)}
        files = {p.name: p for p in DOWNLOADS.iterdir() if p.name != "SHA256SUMS"}
        self.assertEqual(expected.keys(), files.keys())
        for name, path in files.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected[name])
                with ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    for entry in archive.namelist():
                        if entry.endswith((".pyz", ".whl")):
                            with ZipFile(BytesIO(archive.read(entry))) as inner:
                                self.assertIsNone(inner.testzip())

    def test_keepalive_wheel_includes_browser_skill(self):
        source = ROOT / "plugins/jizai-keepalive"
        version = tomllib.loads((source / "pyproject.toml").read_text("utf-8"))["project"]["version"]
        with ZipFile(DOWNLOADS / f"jizai_keepalive-{version}-py3-none-any.whl") as wheel:
            for file in ("jizai_keepalive/__init__.py", "jizai_keepalive/skills/jizai-browser/SKILL.md"):
                self.assertEqual(wheel.read(file).decode().splitlines(), (source / file).read_text("utf-8").splitlines())
            self.assertFalse(any("_versions" in name for name in wheel.namelist()))

    def test_model_reader_matches_the_source(self):
        module = "jizai_model_observer/codex.py"
        source = (ROOT / "plugins/jizai-model-observer" / module).read_text("utf-8")
        with ZipFile(next(DOWNLOADS.glob("jizai_model_observer-*.whl"))) as wheel:
            self.assertEqual(wheel.read(module).decode().splitlines(), source.splitlines())
        with ZipFile(DOWNLOADS / "Jizai-public.zip") as bundle:
            with ZipFile(BytesIO(bundle.read("jizai_models.pyz"))) as tool:
                packaged = tool.read("jizai_model_observer/source.py").decode()
                self.assertEqual(packaged.splitlines(), source.splitlines())

    def test_mcp_in_empty_profiles(self):
        for channel, tools in TOOLS.items():
            with ZipFile(DOWNLOADS / f"Jizai-{channel}.zip") as package:
                for part in tools:
                    name = "jizai_" + part
                    with self.subTest(tool=name), tempfile.TemporaryDirectory() as tmp:
                        app = Path(tmp) / (name + ".pyz")
                        app.write_bytes(package.read(app.name))
                        self.check_mcp(app)

    def check_mcp(self, app):
        name = app.stem
        home = app.parent / "home"
        home.mkdir()
        env = dict(
            os.environ, USERPROFILE=str(home), HOME=str(home),
            APPDATA=str(home / "roaming"), LOCALAPPDATA=str(home / "local"),
            ACEROLA_ORION_HOME=str(home / "context"), CODEX_HOME=str(home / ".codex"),
            KISS_SHOT_WORK_DIR=str(home / "queue"),
        )
        requests = [
            ("initialize", {"protocolVersion": "2025-06-18"}),
            ("tools/list", {}),
            ("tools/call", {"name": name, "arguments": {}}),
            ("ping", {}),
            ("tools/call", {"name": name, "arguments": {"unexpected": 1}}),
            ("tools/call", {"name": "unknown"}),
        ]
        payload = "".join(
            json.dumps(dict(jsonrpc="2.0", id=i, method=method, params=params)) + "\n"
            for i, (method, params) in enumerate(requests)
        )
        process = subprocess.run(
            [sys.executable, "-I", "-S", "-B", app, "mcp"], cwd=home, env=env,
            input=payload.encode(), capture_output=True, check=True, timeout=20,
        )
        replies = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], list(range(len(requests))))
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        tool, = replies[1]["result"]["tools"]
        self.assertEqual(tool["name"], name)
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        report = json.loads(replies[2]["result"]["content"][0]["text"])["sources"][name]
        if name == "jizai_models":
            self.assertEqual(report["reason"], "history_missing")
        if name == "jizai_queue":
            self.assertEqual(report["reason"], "ledger_missing")
        self.assertEqual(replies[3]["result"], {})
        self.assertEqual(replies[4]["error"]["code"], -32602)
        self.assertEqual(replies[5]["error"]["code"], -32601)
        self.assertEqual(list(home.iterdir()), [])

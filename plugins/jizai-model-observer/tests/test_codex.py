import json
import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from jizai_model_observer.codex import Codex
from jizai_model_observer.core import Observer


class CodexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = self.root / "sessions/2026/12/20"
        self.p.mkdir(parents=True)
        self.th, self.failed, self.ok = [str(uuid4()) for _ in range(3)]
        self.file = self.p / ("rollout-2026-12-20T11-20-00-" + self.th + ".jsonl")
        self.t = int(datetime(2026, 12, 20, 13).timestamp())
        db = sqlite3.connect(self.root / "thread_history_1.sqlite")
        db.executescript("""
            create table thread_turns(thread_id,turn_id,status,error_json,started_at,completed_at,duration_ms);
            create table thread_items(thread_id,turn_id,item_type,created_at_ms,item_json);
        """)
        err = json.dumps(
            {
                "message": "audio transcript provider returned an incomplete batch",
                "additionalDetails": "private_stuff",
            }
        )
        db.executemany(
            "insert into thread_turns values(?,?,?,?,?,?,?)",
            [
                (self.th, self.failed, "failed", err, self.t, self.t + 5, 5060),
                (self.th, self.ok, "completed", None, self.t + 60, self.t + 70, 10000),
            ],
        )
        db.execute(
            "insert into thread_items values(?,?,?,?,?)",
            (
                self.th,
                self.ok,
                "userMessage",
                (self.t + 60) * 1000,
                json.dumps(
                    {
                        "content": [
                            {"type": "localAudio", "path": "private_stuff.mp3"},
                            {"type": "text", "text": "private_stuff"},
                        ]
                    }
                ),
            ),
        )
        db.commit()
        db.close()
        self.obs = Observer({"codex": Codex(home=self.root, logs=self.root / "desktop")})
        self.event("turn_context", turn_id=self.failed, model="gpt-6.3-astra")
        self.event(
            "event_msg",
            type="token_count",
            rate_limits={"primary": {"window_minutes": 10080, "used_percent": 11}},
        )
        self.event("turn_context", 60, turn_id=self.ok, model="gpt-6.3-astra")
        self.event(
            "response_item",
            60,
            role="user",
            content=[{"text": "private_stuff served_model gpt-5.6-luna"}],
        )
        for _ in range(2):
            self.event(
                "token_usage_record",
                62,
                turn_id=self.ok,
                model="gpt-6.3-astra",
                response_id="resp_123",
                usage={"input_tokens": 30, "cached_input_tokens": 20, "output_tokens": 10},
            )
        self.event("event_msg", 70, type="task_complete", turn_id=self.ok, time_to_first_token_ms=501)
        self.event(
            "token_usage_record", 86400, turn_id=self.ok, response_id="resp_other", model="other"
        )
        sdir = self.root / "desktop" / datetime.fromtimestamp(self.t, UTC).strftime("%Y/%m/%d")
        sdir.mkdir(parents=True)
        (sdir / "codex-desktop-test.log").write_text(
            self.stamp(42)
            + " info [ephemeral-generation] ephemeral_generation_token_usage feature=thread_summary model=gpt-6-luna\n",
            "utf-8",
        )

    def stamp(self, offset):
        return datetime.fromtimestamp(self.t + offset, UTC).isoformat().replace("+00:00", "Z")

    def event(self, kind, offset=0, **payload):
        with self.file.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(dict(timestamp=self.stamp(offset), ordinal=1, type=kind, payload=payload))
                + "\n"
            )

    def data(self):
        return self.obs.read(date="2026-12-20")["sources"]["codex"]

    def test_accounting_is_not_server_identity(self):
        report = self.data()
        self.assertEqual(report, self.data())
        self.assertEqual(report["selected_models"], {"gpt-6.3-astra": 1})
        self.assertEqual(report["server_models"], {})
        self.assertIsNone(report["mismatch_reports"])
        self.assertEqual(report["routing_evidence"], "no_declarations")
        self.assertEqual(report["auxiliary_models"], {"gpt-6-luna": 1})
        self.assertEqual(report["tokens"]["input_tokens"], 30)
        self.assertEqual(report["audio"]["completed_turns"], 1)
        self.assertEqual(report["recent"][0]["first_token_ms"], 501)
        self.assertEqual(report["recent"][0]["response_id"], "resp_123")
        fault = report["failures"][0]
        self.assertEqual(fault["stage"], "transcription")
        self.assertEqual(fault["duration_ms"], 5060)
        self.assertIsNone(fault["response_id"])
        self.assertEqual(fault["nearby_week_used_pct"], 11)
        self.assertNotIn("private_stuff", json.dumps(report))
        self.assertEqual(report["reroutes"], [])

    def test_explicit_route_and_separate_transport_evidence(self):
        self.data()
        self.event(
            "event_msg", 80, type="model_reroute", from_model="gpt-6.3-astra", to_model="gpt-5.6-luna"
        )
        db = sqlite3.connect(self.root / "logs_2.sqlite")
        db.execute("create table logs(ts,thread_id,target,feedback_log_body)")
        db.executemany(
            "insert into logs values(?,?,?,?)",
            [
                (
                    self.t,
                    self.th,
                    "codex_core::session::startup_prewarm",
                    f'turn.id="{self.failed}"}}: startup websocket prewarm setup failed: tls handshake eof',
                ),
                (
                    self.t + 61,
                    self.th,
                    "codex_core::session",
                    f'turn.id="{self.ok}"}}: server reported model gpt-5.6-luna while requested model was gpt-6.3-astra',
                ),
                (self.t + 61, self.th, "other", "server reported model fake"),
            ],
        )
        db.commit()
        db.close()
        r = self.data()
        self.assertEqual(r["server_models"], {"gpt-5.6-luna": 1})
        self.assertEqual(r["reroutes"][0]["to_model"], "gpt-5.6-luna")
        self.assertIn("tls_handshake_eof", r["failures"][0]["signals"])
        self.assertEqual(r["failures"][0]["stage"], "transcription")
        self.assertEqual(r["recent"][0]["server_model"], "gpt-5.6-luna")

    def test_bad_line_does_not_mask_unsupported_audio(self):
        with self.file.open("ab") as f:
            f.write(b'{"type":bad}\n')
        db = sqlite3.connect(self.root / "thread_history_1.sqlite")
        db.execute(
            "update thread_turns set error_json=? where status='failed'",
            (json.dumps({"message": "400 Audio input is not supported by this model."}),),
        )
        db.commit()
        db.close()
        r = self.data()
        self.assertEqual(r["failures"][0]["stage"], "audio_unsupported")
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["count"], 1)

    def test_runtime_mismatch_survives_a_later_match_and_duplicate_notification(self):
        with sqlite3.connect(self.root / "logs_2.sqlite") as db:
            db.execute("create table logs(ts,thread_id,target,feedback_log_body)")
            for message in (
                "gpt-5.6-luna while requested model was gpt-6.3-astra",
                "gpt-6.3-astra (matches requested model)",
            ):
                db.execute(
                    "insert into logs values(?,?,?,?)",
                    (
                        self.t + 61,
                        self.th,
                        "codex_core::session",
                        f'turn.id="{self.ok}"}}: server reported model {message}',
                    ),
                )
        db.close()
        r = self.data()
        self.assertEqual(r["reroute_count"], 1)
        self.assertEqual(r["reroutes"][0]["from_model"], "gpt-6.3-astra")
        self.assertEqual(r["reroutes"][0]["to_model"], "gpt-5.6-luna")
        self.assertEqual(
            [s["model"] for s in r["recent"][0]["server_reports"]], ["gpt-5.6-luna", "gpt-6.3-astra"]
        )
        self.event(
            "event_msg",
            62,
            turn_id=self.ok,
            type="model_reroute",
            from_model="gpt-6.3-astra",
            to_model="gpt-5.6-luna",
        )
        self.assertEqual(self.data()["reroute_count"], 1)
        self.assertEqual(self.data()["reroutes"][0]["evidence"], ["runtime_log", "model_reroute"])

    def test_catalog_changes_without_history_writes(self):
        path = self.root / "models_cache.json"
        path.write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "slug": "future-1",
                            "visibility": "list",
                            "context_window": 128,
                            "input_modalities": ["text", "audio"],
                            "base_instructions": "PRIVATE",
                        }
                    ]
                }
            )
        )
        before = set(self.root.rglob("*"))
        obs = Observer({"codex": Codex(home=self.root, logs=self.root / "desktop")})

        def current():
            return obs.read()["sources"]["codex"]["catalog"]

        first = current()
        self.assertEqual(first["models"][0]["input_modalities"], ["text", "audio"])
        self.assertEqual(first["added"], [])
        self.assertNotIn("PRIVATE", json.dumps(first))
        path.write_text("bad")
        self.assertEqual(current()["status"], "unavailable")
        path.write_text('{"models":[{"slug":"future-2"}]}')
        self.assertEqual(current()["added"], ["future-2"])
        self.assertEqual(set(self.root.rglob("*")), before)

    def test_steer_delay_uses_last_steer_not_whole_turn(self):
        self.event(
            "event_msg", 5.91, type="task_complete", turn_id=self.failed, time_to_first_token_ms=None
        )
        p = next((self.root / "desktop").rglob("*.log"))
        with p.open("a", encoding="utf-8") as f:
            f.write(
                self.stamp(0.45)
                + f" info [AppServerConnection] response_routed conversationId={self.th} errorCode=null method=turn/steer ok\n"
            )
        r = self.data()["failures"][0]
        self.assertEqual(r["since_steer_ms"], 5460)
        self.assertEqual(r["duration_ms"], 5060)

    def test_missing_history_never_creates_files(self):
        home = self.root / "absent"
        out = Observer({"codex": Codex(home=home)}).read()
        self.assertEqual(out["sources"]["codex"]["status"], "unavailable")
        self.assertEqual(out["sources"]["codex"]["reason"], "history_missing")
        self.assertFalse(home.exists())

    def test_partial_error_metadata_preserves_completed_turns(self):
        db = sqlite3.connect(self.root / "thread_history_1.sqlite")
        try:
            for value in ("{", "null", '{"message":123}'):
                with self.subTest(value=value):
                    db.execute("update thread_turns set error_json=? where turn_id=?", (value, self.failed))
                    db.commit()
                    report = self.data()
                    self.assertEqual(report["status"], "partial")
                    self.assertIn("malformed_record", report["warnings"])
                    self.assertEqual(report["turns"]["completed"], 1)
                    self.assertEqual(report["failures"][0]["stage"], "other")
        finally:
            db.close()

    def test_partial_item_metadata_does_not_hide_valid_audio_or_tokens(self):
        db = sqlite3.connect(self.root / "thread_history_1.sqlite")
        try:
            for value in ("{", '{"content":["plain text"]}'):
                db.execute("insert into thread_items values(?,?,?,?,?)",
                           (self.th, self.ok, "userMessage", self.t * 1000, value))
            db.commit()
        finally:
            db.close()
        report = self.data()
        self.assertEqual(report["status"], "partial")
        self.assertIn("malformed_record", report["warnings"])
        self.assertEqual(report["audio"]["files"], 1)
        self.assertEqual(report["tokens"]["input_tokens"], 30)
        self.assertNotIn("plain text", json.dumps(report))

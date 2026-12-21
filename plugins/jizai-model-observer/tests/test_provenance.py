import json
import sqlite3
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from jizai_model_observer.context import Context
from jizai_model_observer.core import Observer


class ProvenanceTests(unittest.TestCase):
    def test_orion_records_both_fields_no_false_routing_and_replacement(self):
        from acerola_orion.ledger import OrionLedger

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "ledger.db"
            conv = root / "brain" / str(uuid4()) / ".system_generated/logs"
            conv.mkdir(parents=True)
            path = conv / "transcript.jsonl"
            ledger = OrionLedger(db, root / "brain", root / "ann")
            obs = Observer({"ctx": Context(root)})

            def query():
                return obs.read()["sources"]["ctx"]

            def step(n, **kw):
                return (
                    json.dumps(
                        dict(
                            step_index=n,
                            created_at=datetime.now(UTC).isoformat(),
                            type="PLANNER_RESPONSE",
                            input_tokens=3,
                            **kw,
                        )
                    )
                    + "\n"
                )

            change = (
                json.dumps(
                    dict(
                        type="USER_INPUT",
                        content="Model Selection" + chr(96) + " from None to Gemini 6.3 (High).",
                    )
                )
                + "\n"
            )
            path.write_text(change + step(1) + step(2, model="gemini-6.3"), encoding="utf8")
            ledger.sync_transcripts()
            r = query()
            self.assertEqual(r["count"], 2)
            a, b = r["recent"]
            self.assertEqual(a["selected_model"], "Gemini 6.3 (High)")
            self.assertEqual(a["reported_model"], "gemini-6.3")
            self.assertIsNone(b["reported_model"])
            self.assertEqual(b["model_source"], "selection")
            with path.open("a", encoding="utf8") as f:
                f.write(step(2, model_name="gemini-other"))
            ledger.sync_transcripts()
            self.assertEqual(query()["recent"][0]["reported_model"], "gemini-other")
            path.write_text(step(1, model="new-model"), encoding="utf8")
            ledger.sync_transcripts()
            self.assertIsNone(query()["recent"][0]["selected_model"])
            self.assertEqual(query()["count"], 1)
            conn = sqlite3.connect(db)
            try:
                self.assertEqual(
                    conn.execute("SELECT count(*) FROM step_model_sources").fetchone()[0], 1
                )
                conn.execute("DROP TABLE step_model_sources")
            finally:
                conn.close()
            legacy = query()["recent"][0]
            self.assertEqual(legacy["model_source"], "legacy")
            self.assertIsNone(legacy["reported_model"])

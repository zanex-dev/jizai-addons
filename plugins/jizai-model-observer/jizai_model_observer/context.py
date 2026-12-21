"""Optional context and cache statistics. No gateway required."""

import os
import re
import sqlite3
from collections import Counter
from pathlib import Path

from jizai_model_observer.core import database, model_name, timestamp


def _label(value):
    if model_name(value):
        return value
    if (
        isinstance(value, str)
        and len(value) <= 96
        and re.fullmatch(r"(?:gemini|claude|gpt|google|openai|model)[a-z0-9 ._():+-]+", value, re.I)
        and all(not word.lower().startswith(("sk-", "ghp_", "eyj", "gho_")) for word in value.split())
    ):
        return value
    return None


def _ledger(home, q):
    models, totals, recent = Counter(), Counter(), []
    sources, reported, selected = Counter(), Counter(), Counter()
    with database(home / "ledger.db") as db:
        db.execute("BEGIN")
        has_sources = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='step_model_sources'"
        ).fetchone()
        projection = (
            "m.conv_id AS recorded, m.selected_model, m.reported_model"
            if has_sources
            else "NULL AS recorded,NULL AS selected_model,NULL AS reported_model"
        )
        join = "LEFT JOIN step_model_sources m USING(conv_id,step_index)" if has_sources else ""
        for r in db.execute(
            f"""
            SELECT ts_epoch, model_raw, input_tokens,cache_read_tokens,output_tokens, {projection}
            FROM step_ledger {join} WHERE ts_epoch>=? AND ts_epoch<? ORDER BY ts_epoch DESC,step_index DESC
        """,
            (q.start, q.end),
        ):
            name = _label(r["model_raw"]) or "unknown"
            choice, reply = _label(r["selected_model"]), _label(r["reported_model"])
            if choice:
                selected[choice] += 1
            if reply:
                reported[reply] += 1
            source = (
                "legacy"
                if r["recorded"] is None
                else "response"
                if reply
                else "selection"
                if choice
                else "unknown"
            )
            sources[source] += 1
            models[name] += 1
            counts = {k: int(r[k]) for k in ("input_tokens", "cache_read_tokens", "output_tokens")}
            totals.update(counts)
            if len(recent) < q.limit:
                recent.append(
                    dict(
                        at=timestamp(r["ts_epoch"]),
                        ledger_model=name,
                        selected_model=choice,
                        reported_model=reply,
                        model_source=source,
                        **counts,
                    )
                )
        row = db.execute(
            """
            SELECT ts_epoch,gemini_5h,gemini_weekly,p3_5h,p3_weekly
            FROM quota_snapshots WHERE ts_epoch>=? AND ts_epoch<? ORDER BY ts_epoch DESC,rowid DESC LIMIT 1
        """,
            (q.start, q.end),
        ).fetchone()
    remaining = (
        {
            k: round(row[k] * 100, 3)
            for k in row.keys()
            if k != "ts_epoch" and type(row[k]) in (int, float) and 0 <= row[k] <= 1
        }
        if row
        else {}
    )
    return dict(
        count=models.total(),
        ledger_models=dict(models),
        model_sources=dict(sources),
        selected_models_by_step=dict(selected),
        reported_models_by_step=dict(reported),
        tokens=dict(totals),
        recent=recent,
        quota_at=timestamp(row["ts_epoch"]) if row else None,
        quota_remaining_pct=remaining,
    )


class Context:
    def __init__(self, home=None):
        self.home = Path(
            home or os.environ.get("ACEROLA_ORION_HOME") or Path.home() / ".gemini/acerola_orion"
        )
        self.isolated = home is not None or bool(os.environ.get("ACEROLA_ORION_HOME"))

    def __call__(self, q):
        result = {"unit": "steps", "backend_identity": "unknown", "warnings": []}
        try:
            result.update(_ledger(self.home, q))
        except (sqlite3.Error, OSError, ValueError, TypeError):
            result["warnings"].append("ledger_unavailable")
        if q.live and not self.isolated:
            try:
                from acerola_orion.protocol import collect_pulse

                pulse = collect_pulse()
                result["cache"] = {k: pulse.cache[k] for k in ("phase", "remaining_sec", "hit_rate")}
                result["context_tokens"] = pulse.context["tokens"]
                result["language_servers"] = pulse.guard.get("language_servers")
            except (ImportError, OSError, sqlite3.Error, KeyError, ValueError):
                result["warnings"].append("radar_unavailable")
        result["status"] = (
            "ok"
            if not result["warnings"]
            else ("partial" if "count" in result or "cache" in result else "unavailable")
        )
        return result

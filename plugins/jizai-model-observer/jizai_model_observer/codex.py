"""Local Codex history. The selected model is never treated as a server declaration."""

import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .catalog import Catalog
from .core import Cursor, database, model_name, timestamp

_USAGE = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
_ID = re.compile(r"[0-9a-fA-F-]{36}")
_TURN = re.compile(r'(?:turn\.id|turn_id|submission\.id)="?([0-9a-f-]{36})')
_SERVER = re.compile(
    r"server reported model ([\w.+:-]+) (?:while requested model was ([\w.+:-]+)|\(matches requested model\))"
)
_META = re.compile(
    rb'^\{"timestamp"\s*:\s*"[^"]+",\s*(?:"ordinal"\s*:\s*\d+,\s*)?'
    rb'"type"\s*:\s*"(?:turn_context|token_usage_record|event_msg)"'
)
_EVENT = re.compile(rb'"type"\s*:\s*"(?:task_complete|model_reroute|token_count)"')


def _stage(error, warnings):
    if not error:
        return None
    try:
        record = json.loads(error)
    except (ValueError, TypeError, RecursionError):
        record = None
    if not isinstance(record, dict) or not isinstance(record.get("message"), str):
        warnings.add("malformed_record")
        return "other"
    msg = record["message"].lower()
    if "audio transcript provider returned an incomplete batch" in msg:
        return "transcription"
    if "audio input is not supported by this model" in msg:
        return "audio_unsupported"
    if "tls handshake" in msg:
        return "tls"
    return "other"


def _meta(line, q):
    # Do not deserialize chat, reasoning, tool output or embedded media.
    if not _META.match(line):
        if not line.endswith(b"}"):
            raise ValueError("Incomplete JSON record")
        return None
    if b'"event_msg"' in line[:130] and not _EVENT.search(line[:440]):
        return None
    doc = json.loads(line)
    t = datetime.fromisoformat(doc["timestamp"]).timestamp()
    if not q.start <= t < q.end:
        return None
    p = doc["payload"]
    kind = p["type"] if doc["type"] == "event_msg" else doc["type"]
    tid = p.get("turn_id")
    if kind == "turn_context":
        return t, tid, "selected", model_name(p.get("model"))
    if kind == "token_usage_record":
        rid = p.get("response_id")
        if not isinstance(rid, str) or not re.fullmatch(r"resp_[a-zA-Z0-9_-]{1,124}", rid):
            rid = None
        counts = {k: int(p["usage"].get(k, 0)) for k in _USAGE}
        return t, tid, "usage", (rid, model_name(p.get("model")), counts)
    if kind == "model_reroute":
        return t, tid, "route", {k: model_name(p.get(k)) for k in ("from_model", "to_model")}
    if kind == "task_complete":
        latency = p.get("time_to_first_token_ms")
        return t, tid, "completed", latency if type(latency) is int else None
    if kind == "token_count":
        limits = p.get("rate_limits") or {}
        for key in ("primary", "secondary"):
            window = limits.get(key) or {}
            if (
                limits.get("limit_id", "codex") == "codex"
                and window.get("window_minutes") == 10080
                and type(window.get("used_percent")) in (float, int)
                and 0 <= window["used_percent"] <= 100
            ):
                return t, tid, "quota", window["used_percent"]


def _desktop(line, q):
    if b"[ephemeral-generation] ephemeral_generation_token_usage " in line:
        tag = re.search(rb"\bfeature=(thread_summary|thread_title|thread_description)\b", line)
        model = re.search(rb"\bmodel=(\S+)", line)
        if not tag or not model:
            return None
        kind, value = "aux", model_name(model[1].decode())
    elif (
        b"[AppServerConnection] response_routed " in line
        and b"method=turn/steer " in line
        and b"errorCode=null" in line
    ):
        conversation = re.search(rb"conversationId=([a-f0-9-]{36})", line)
        if not conversation:
            return None
        kind, value = "steer", conversation[1].decode()
    else:
        return None
    t = datetime.fromisoformat(line.split(b" ", 1)[0].decode()).timestamp()
    if q.start <= t < q.end and value:
        return t, kind, value


def _history(home, q, warnings):
    turns = {}
    with database(home / "thread_history_1.sqlite") as db:
        for r in db.execute(
            """
            SELECT thread_id,turn_id,status,error_json,started_at,completed_at,duration_ms
            FROM thread_turns WHERE (started_at>=? AND started_at<?)
            OR (started_at<? AND completed_at>=?) ORDER BY started_at DESC
        """,
            (q.start, q.end, q.start, q.start),
        ):
            tid = r["turn_id"]
            if not _ID.fullmatch(tid) or not _ID.fullmatch(r["thread_id"]):
                continue
            state = r["status"] if r["status"] in ("completed", "failed", "interrupted") else "unclosed"
            turns[tid] = dict(
                turn_id=tid,
                thread_id=r["thread_id"],
                status=state,
                start=r["started_at"],
                end=r["completed_at"],
                duration_ms=r["duration_ms"],
                stage=_stage(r["error_json"], warnings),
                audio_files=0,
                selected_model=None,
                server_model=None,
                server_reports=[],
                first_token_ms=None,
                response_id=None,
                responses=0,
                signals=[],
            )
        for r in db.execute(
            """
            SELECT i.turn_id,
                   count(CASE WHEN p.type='object' THEN
                       CASE WHEN json_extract(p.value,'$.type') IN ('localAudio','audio','input_audio') THEN 1 END
                   END),
                   max(CASE WHEN json_valid(i.item_json) THEN 0 ELSE 1 END)
            FROM thread_items i LEFT JOIN
                json_each(CASE WHEN json_valid(i.item_json) THEN i.item_json END, '$.content') p
            WHERE i.item_type='userMessage' AND i.created_at_ms>=? AND i.created_at_ms<?
            GROUP BY i.turn_id
        """,
            (int(q.start * 1000), int(q.end * 1000)),
        ):
            if r[2]:
                warnings.add("malformed_record")
            if r[0] in turns:
                turns[r[0]]["audio_files"] = r[1]
    return turns


def _diagnostics(home, q, turns):
    servers, retries = Counter(), 0
    changes = []
    coverage = {}
    try:
        with database(home / "logs_2.sqlite") as db:
            db.execute("BEGIN")
            order = (
                "ts, ts_nanos, id"
                if {"ts_nanos", "id"} <= {row[1] for row in db.execute("PRAGMA table_info(logs)")}
                else "ts, rowid"
            )
            lo, hi = db.execute(
                "SELECT min(ts),max(ts) FROM logs WHERE ts>=? AND ts<?", (q.start, q.end)
            ).fetchone()
            if lo is not None:
                coverage = {"from": timestamp(lo), "to": timestamp(hi)}
            for ts, th, target, msg in db.execute(
                f"""
                SELECT ts, thread_id, target, feedback_log_body FROM logs WHERE ts>=? AND ts<?
                AND target IN ('codex_core::session','codex_core::session::startup_prewarm',
                               'codex_core::responses_retry') ORDER BY {order}
            """,
                (q.start, q.end),
            ):
                match = _TURN.search(msg)
                row = turns.get(match[1]) if match else None
                if row and th != row["thread_id"]:
                    row = None
                if target == "codex_core::session" and (m := _SERVER.search(msg)):
                    if name := model_name(m[1]):
                        servers[name] += 1
                        requested = model_name(m[2]) if m[2] else name
                        at = timestamp(ts)
                        if row:
                            row["server_model"] = name
                            row["server_reports"].append(dict(at=at, model=name, requested=requested))
                        if requested and requested.casefold() != name.casefold():
                            changes.append(
                                dict(
                                    at=at,
                                    thread_id=th if isinstance(th, str) and _ID.fullmatch(th) else None,
                                    turn_id=match[1]
                                    if match and (not turns.get(match[1]) or row)
                                    else None,
                                    from_model=requested,
                                    to_model=name,
                                    evidence=["runtime_log"],
                                )
                            )
                elif target.endswith("startup_prewarm") and "tls handshake eof" in msg and row:
                    row["signals"].append("tls_handshake_eof")
                elif target.endswith("responses_retry") and "retrying response stream" in msg:
                    retries += 1
                    if row:
                        row["signals"].append("stream_retry")
    except sqlite3.Error:
        return {}, {}, None, []
    return coverage, dict(servers), retries if coverage else None, changes


def _merge_routes(events, changes):
    # A notification and a runtime declaration may describe one switch. Never merge
    # unrelated turns or two independent declarations based on their model names.
    index = defaultdict(list)
    for row in changes:
        index[row["thread_id"], row["from_model"], row["to_model"]].append(row)
    result = list(changes)
    for event in events:
        pair = index[event["thread_id"], event["from_model"], event["to_model"]]
        candidates = [
            r
            for r in pair
            if len(r["evidence"]) == 1
            and (
                r["turn_id"] == event["turn_id"]
                if event["turn_id"] and r["turn_id"]
                else abs(
                    (
                        datetime.fromisoformat(r["at"]) - datetime.fromisoformat(event["at"])
                    ).total_seconds()
                )
                <= 2
            )
        ]
        if len(candidates) == 1:
            candidates[0]["evidence"].append("model_reroute")
        else:
            result.append(event)
    return result


class Codex:
    def __init__(self, home=None, logs=None):
        self.home = Path(home or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        self.logs = Path(logs or local / "Codex/Logs")
        self._day = None
        self._cursors = {}
        self.catalog = Catalog(self.home)

    def __call__(self, q):
        if self._day != q.day:
            self._day, self._cursors = q.day, {}
        if not (self.home / "thread_history_1.sqlite").is_file():
            return {"status": "unavailable", "reason": "history_missing"}
        warnings = set()
        turns = _history(self.home, q, warnings)
        wanted = {r["thread_id"] for r in turns.values()}
        selected, totals, auxiliary = Counter(), Counter(), Counter()
        routes, quota, steers = [], [], defaultdict(list)
        ids, found, seen = set(), set(), set()

        def records(path, parser):
            seen.add(path)
            cursor = self._cursors.setdefault(path, Cursor())
            try:
                rows = cursor.read(path, lambda line: parser(line, q))
            except OSError:
                warnings.add("log_unreadable")
                return ()
            if cursor.invalid:
                warnings.add("malformed_record")
            return rows

        for root, pattern in (
            ("sessions", "????/??/??/rollout-*.jsonl"),
            ("archived_sessions", "rollout-*.jsonl"),
        ):
            base = self.home / root
            for path in base.glob(pattern):
                th = path.stem[-36:]
                if th not in wanted or not path.resolve().is_relative_to(base.resolve()):
                    continue
                found.add(th)
                for t, tid, kind, value in records(path, _meta):
                    row = turns.get(tid)
                    if kind == "selected" and row:
                        row["selected_model"] = value
                    elif kind == "completed" and row:
                        row["first_token_ms"] = value
                        row["end"] = t
                    elif kind == "quota":
                        quota.append((t, value))
                    elif kind == "route" and value["from_model"] and value["to_model"]:
                        routes.append(
                            dict(
                                at=timestamp(t),
                                thread_id=th,
                                turn_id=tid if isinstance(tid, str) and _ID.fullmatch(tid) else None,
                                evidence=["model_reroute"],
                                **value,
                            )
                        )
                    elif kind == "usage":
                        rid, name, counts = value
                        if rid and rid in ids:
                            continue
                        if rid:
                            ids.add(rid)
                        else:
                            warnings.add("missing_response_id")
                        selected[name or "unknown"] += 1
                        totals.update(counts)
                        if row:
                            row["responses"] += 1
                            row["response_id"] = rid
                            row["usage_model"] = name
        if wanted - found:
            warnings.add("missing_rollout")
        # Desktop log folders use UTC, while the user's calendar day is local.
        first = datetime.fromtimestamp(q.start, UTC).date()
        last = datetime.fromtimestamp(q.end - 1, UTC).date()
        for i in range(-1, (last - first).days + 1):
            folder = self.logs / (first + timedelta(days=i)).strftime("%Y/%m/%d")
            for path in folder.glob("codex-desktop-*.log"):
                for t, kind, value in records(path, _desktop):
                    if kind == "aux":
                        auxiliary[value] += 1
                    else:
                        steers[value].append(t)
        self._cursors = {p: c for p, c in self._cursors.items() if p in seen}
        coverage, servers, retries, changes = _diagnostics(self.home, q, turns)
        routes = _merge_routes(routes, changes)
        if not coverage and wanted:
            warnings.add("runtime_log_unavailable")
        quota.sort()

        def render(row):
            r = row.copy()
            r["server_report_count"] = len(row["server_reports"])
            r["server_reports"] = row["server_reports"][-q.limit :]
            start, end = r.pop("start"), r.pop("end")
            r["started_at"] = timestamp(start)
            r["ended_at"] = timestamp(end) if end else None
            if end and r["stage"]:
                inputs = [t for t in steers[r["thread_id"]] if start <= t <= end]
                if inputs:
                    r["last_steer_at"] = timestamp(max(inputs))
                    r["since_steer_ms"] = round(1000 * (end - max(inputs)))
                if quota:
                    t, pct = min(quota, key=lambda p: abs(p[0] - end))
                    if abs(t - end) <= 120:
                        r.update(nearby_week_used_pct=pct, quota_at=timestamp(t))
            return r

        rows = [r for r in turns.values() if q.start <= r["start"] < q.end]
        failures = [
            r
            for r in turns.values()
            if r["status"] == "failed" and q.start <= (r["end"] or r["start"]) < q.end
        ]
        audio = [r for r in turns.values() if r["audio_files"]]
        return dict(
            status="partial" if warnings else "ok",
            warnings=sorted(warnings),
            count=selected.total(),
            unit="responses",
            selected_models=dict(selected),
            turn_selections=dict(Counter(r["selected_model"] for r in rows if r["selected_model"])),
            catalog=self.catalog.read() if q.live else None,
            tokens=dict(totals),
            server_models=servers,
            routing_evidence="server_declarations"
            if servers
            else "events_only"
            if routes
            else "no_declarations",
            backend_identity="unknown",
            runtime_log=coverage,
            stream_retries=retries,
            auxiliary_models=dict(auxiliary),
            turns=dict(Counter(r["status"] for r in rows)),
            audio={
                "files": sum(r["audio_files"] for r in audio),
                "completed_turns": sum(r["status"] == "completed" for r in audio),
            },
            last_week_used_pct=quota[-1][1] if quota else None,
            reroute_count=len(routes),
            mismatch_reports=len(changes) if servers else None,
            reroutes=sorted(routes, key=lambda e: e["at"], reverse=True)[: q.limit],
            failure_count=len(failures),
            failures=list(map(render, failures[: q.limit])),
            recent=list(map(render, rows[: q.limit])),
        )

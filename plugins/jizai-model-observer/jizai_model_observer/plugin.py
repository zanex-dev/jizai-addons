"""Lazy installation through the host command registry and optional signal stream."""

import json
from importlib.metadata import entry_points
from threading import Lock

from jizaihou.signal.schema import LogLineEvent
from jizaihou.signal.sources import SourceCapabilityTier

from .core import Observer


def discover():
    from .codex import Codex

    obs = Observer({"codex": Codex()})
    for entry in entry_points(group="jizai_model_observer.sources"):
        try:
            collect = entry.load()()
        except Exception as exc:
            # Never let a broken optional binding take down independent sources.
            def collect(q, reason=type(exc).__name__):
                return {"status": "unavailable", "reason": reason}

        obs.add(entry.name, collect)
    return obs


class Plugin:
    name = "model_observer"
    version = "0.1.0"

    def __init__(self, observer=None):
        self._observer = observer
        self._lock = Lock()

    def setup(self, ctx):
        ctx.register_command(
            "model_snapshot", self.snapshot, summary="Read local model activity and failures"
        )

    def snapshot(self, **options):
        with self._lock:
            if self._observer is None:
                self._observer = discover()
        return self._observer.read(**options)


def create_plugin():
    return Plugin()


class ModelSignalSource:
    """Optional, bounded status events for LiveSignalSession.extra_sources."""

    tier = SourceCapabilityTier.OPTIONAL

    def __init__(self, observer=None, interval_ms=3000):
        self.observer = observer if observer is not None else discover()
        self.interval = max(1000, interval_ms)
        self.next_poll = 0
        self._previous = {}
        self._status = {"status": "idle"}

    def poll(self, ts_ms):
        if self.observer is None or ts_ms < self.next_poll:
            return []
        self.next_poll = ts_ms + self.interval
        reports = self.observer.read(limit=1)["sources"]
        events, states = [], {}
        for name, r in reports.items():
            states[name] = r["status"]
            summary = dict(
                source=name,
                status=r["status"],
                count=r.get("count"),
                failures=r.get("failure_count"),
                reroutes=r.get("reroute_count"),
                catalog_size=(r.get("catalog") or {}).get("count"),
                catalog_added=(r.get("catalog") or {}).get("added"),
                inflight=r.get("gateway", {}).get("inflight_streams"),
                retries=r.get("stream_retries"),
                tls=sum("tls_handshake_eof" in e["signals"] for e in r.get("failures", [])),
            )
            message = json.dumps(summary, separators=(",", ":"))
            if self._previous.get(name) != message:
                events.append(LogLineEvent(ts_ms, "models", message, name))
                self._previous[name] = message
        self._status = {
            "status": "ok" if states and set(states.values()) == {"ok"} else "degraded",
            "sources": states,
        }
        return events

    def capability_status(self):
        return self._status

    def close(self):
        self.observer = None
        self._status = {"status": "closed"}

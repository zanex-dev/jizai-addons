"""Observe the current local catalog. Only the explicitly launched watcher writes history."""

import json
import os
import time
from pathlib import Path

from .core import model_name, timestamp


def _json(path, fallback):
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 16 * 1024 * 1024:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, RecursionError):
        return fallback
    return fallback


class Catalog:
    def __init__(self, home):
        self.home = home
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "Jizaihou"
        self.bank = local / "fingerprint/active.json"
        self.path = (
            local / "catalog.json" if home.resolve() == (Path.home() / ".codex").resolve() else None
        )
        self.seen = {}
        self.previous = None

    def read(self):
        models = _json(self.home / "models_cache.json", {}).get("models")
        if not isinstance(models, list):
            return {"status": "unavailable"}
        archive = _json(self.path, {}) if self.path else {}
        saved = archive.get("seen")
        if isinstance(saved, dict):
            for key, t in saved.items():
                if model_name(key) and type(t) in (float, int) and 0 < t <= time.time():
                    self.seen[key] = min(self.seen.get(key, t), t)
        bank = _json(self.bank, {})
        covered = bank.get("ids")
        now = time.time()
        records = {}
        for item in models:
            if not isinstance(item, dict) or not (slug := model_name(item.get("slug"))):
                continue
            modalities = item.get("input_modalities")
            window = item.get("context_window")
            records[slug] = dict(
                model=slug,
                first_seen=timestamp(self.seen.setdefault(slug, now)),
                visible=item.get("visibility") == "list",
                context_window=window if type(window) is int and window > 0 else None,
                input_modalities=[k for k in ("text", "audio", "image", "video") if k in modalities]
                if isinstance(modalities, list)
                else None,
                fingerprint_covered=slug in covered if isinstance(covered, list) else None,
            )
        if not records:
            return {"status": "unavailable"}
        previous = self.previous
        if previous is None and isinstance(archive.get("current"), list):
            previous = {s for s in archive["current"] if model_name(s)}
        self.previous = set(records)
        return dict(
            status="ok",
            count=len(records),
            models=list(records.values()),
            added=sorted(self.previous - previous) if previous is not None else [],
            removed=sorted(previous - self.previous) if previous is not None else [],
            tracking="local_history" if saved else "process",
        )


def watch():
    from installer import _atomic

    from .core import Observer
    from .source import Codex

    source = Codex()
    catalog = source.catalog
    obs = Observer({"models": source})
    last = None
    print("本地模型监测已启动，每 5 秒刷新。按 Ctrl+C 结束。", flush=True)
    try:
        while True:
            report = obs.read()["sources"]["models"]
            view = report.get("catalog") or {}
            if view.get("status") == "ok" and catalog.path:
                body = json.dumps(
                    dict(seen=catalog.seen, current=sorted(catalog.previous)), sort_keys=True
                ).encode()
                before = catalog.path.read_bytes() if catalog.path.exists() else None
                if body != before:
                    _atomic(catalog.path, body, before)
            state = (
                report.get("status"),
                report.get("reroute_count"),
                report.get("server_models") or "缺少声明",
                view.get("count"),
            )
            if state != last or view.get("added") or view.get("removed"):
                print(
                    time.strftime("%H:%M:%S"),
                    "状态",
                    state[0],
                    "路由变化",
                    state[1],
                    "服务端声明",
                    state[2],
                    "目录",
                    state[3],
                    "新增",
                    view.get("added"),
                    "移除",
                    view.get("removed"),
                    flush=True,
                )
                last = state
            time.sleep(5)
    except KeyboardInterrupt:
        return

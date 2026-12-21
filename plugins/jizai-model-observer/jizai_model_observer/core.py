"""Provider-neutral queries, local SQLite reads and incremental text records."""

import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date as Day
from datetime import datetime, time, timedelta
from hashlib import blake2s
from pathlib import Path
from threading import RLock
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Query:
    day: Day
    start: float
    end: float
    live: bool
    limit: int


class Source(Protocol):
    def __call__(self, query: Query) -> dict: ...


def timestamp(epoch):
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="milliseconds")


def database(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", timeout=0.25, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return closing(db)


def model_name(value):
    # No free text, URLs, credentials or arbitrary object fields in model labels.
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+-]{0,95}", value):
        if not value.lower().startswith(("sk-", "ghp_", "eyj", "xox")):
            return value
    return None


class Observer:
    def __init__(self, sources=None):
        self._lock = RLock()
        self.sources = {}
        for name, source in (sources or {}).items():
            self.add(name, source)

    def add(self, name: str, source: Source):
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name) or name == "all" or not callable(source):
            raise ValueError("Invalid source")
        with self._lock:
            if name in self.sources:
                raise ValueError("Duplicate source")
            self.sources[name] = source

    def remove(self, name):
        with self._lock:
            del self.sources[name]

    def read(self, *, date=None, source="all", limit=5):
        now = datetime.now()
        if type(limit) is not int or not 1 <= limit <= 50 or not isinstance(source, str):
            raise ValueError("Invalid limit or source")
        if date is not None and (
            not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", date)
        ):
            raise ValueError("Use YYYY-MM-DD")
        day = Day.fromisoformat(date) if date else now.date()
        if day > now.date() or day.year < 1971:
            raise ValueError("Date outside history")
        q = Query(
            day,
            datetime.combine(day, time.min).timestamp(),
            datetime.combine(day + timedelta(days=1), time.min).timestamp(),
            day == now.date(),
            limit,
        )
        reports = {}
        with self._lock:
            if source != "all" and source not in self.sources:
                raise ValueError("Unknown source")
            for name, collect in self.sources.items():
                if source not in ("all", name):
                    continue
                try:
                    reports[name] = collect(q)
                except Exception as exc:
                    # Extension failures stay local. Exception messages can contain private data.
                    reports[name] = {"status": "unavailable", "reason": type(exc).__name__}
        return {"date": day.isoformat(), "observed_at": timestamp(now.timestamp()), "sources": reports}


class Cursor:
    """Keep only parsed metadata. Commit on newline, reset on rotation/truncation."""

    def __init__(self):
        self._identity = None
        self._offset = 0
        self._mark = None
        self.rows = []
        self.invalid = 0

    @staticmethod
    def _boundary(f, offset):
        start = max(0, offset - 96)
        f.seek(start)
        return blake2s(f.read(offset - start), digest_size=12).digest()

    def read(self, path, parse):
        with path.open("rb") as f:
            stat = os.fstat(f.fileno())
            identity = stat.st_dev, stat.st_ino
            if (
                identity != self._identity
                or stat.st_size < self._offset
                or self._mark != self._boundary(f, self._offset)
            ):
                self._offset, self.invalid = 0, 0
                self.rows.clear()
                self._identity = identity
            f.seek(self._offset)
            while f.tell() < stat.st_size:
                line = f.readline(65537)
                oversized = len(line) > 65536
                while line and not line.endswith(b"\n"):
                    line = f.readline(65537)
                if not line:  # Writer hasn't closed this record yet.
                    break
                if not oversized:
                    try:
                        row = parse(line.rstrip(b"\r\n"))
                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                        AttributeError,
                        OverflowError,
                        RecursionError,
                    ):
                        self.invalid += 1
                    else:
                        if row is not None:
                            self.rows.append(row)
                self._offset = f.tell()
            self._mark = self._boundary(f, self._offset)
        return self.rows

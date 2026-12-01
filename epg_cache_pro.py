"""SIECIOR TV PRO - persistent EPG cache."""

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


class EPGCachePRO:
    VERSION = 1
    TTL = 86400
    HORIZON = 259200

    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)

        with self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS epg_events (
                    source TEXT NOT NULL,
                    sref TEXT NOT NULL,
                    begin_ts INTEGER NOT NULL,
                    end_ts INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (source, sref, begin_ts)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS epg_state (
                    source TEXT NOT NULL,
                    sref TEXT NOT NULL,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (source, sref)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_epg_end
                ON epg_events(source, sref, end_ts)
            """)
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.path, timeout=3.0)
        try:
            db.execute("PRAGMA busy_timeout=3000")
            db.execute("PRAGMA synchronous=NORMAL")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def source_key(profile):
        return json.dumps(
            [
                str(profile.get("ip", "")),
                str(profile.get("web_port", "")),
                str(profile.get("username", "")),
                bool(profile.get("is_backup", False))
            ],
            separators=(",", ":")
        )

    def store(self, source, sref, events, now=None):
        now = int(time.time() if now is None else now)

        if not source or not sref:
            return 0

        rows = {}

        for event in events or []:
            if not isinstance(event, dict):
                continue

            try:
                begin = int(event.get("begin_timestamp") or 0)
                duration = int(event.get("duration_sec") or 0)
            except (TypeError, ValueError, OverflowError):
                continue

            end = begin + duration

            if begin <= 0 or duration <= 0:
                continue

            if end <= now or begin >= now + self.HORIZON:
                continue

            payload = dict(event)
            payload.pop("_progress", None)
            payload["begin_timestamp"] = begin
            payload["duration_sec"] = duration

            rows[begin] = (
                source,
                sref,
                begin,
                end,
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    separators=(",", ":")
                )
            )

        # Empty or invalid response never destroys valid EPG.
        if not rows:
            return 0

        with self._connection() as db:
            previous = db.execute(
                """
                SELECT updated_at FROM epg_state
                WHERE source=? AND sref=?
                """,
                (source, sref)
            ).fetchone()

            if previous and previous[0] > now:
                return 0

            db.executemany(
                """
                INSERT OR REPLACE INTO epg_events
                (source, sref, begin_ts, end_ts, payload)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows.values()
            )

            db.execute(
                """
                INSERT OR REPLACE INTO epg_state
                (source, sref, updated_at)
                VALUES (?, ?, ?)
                """,
                (source, sref, now)
            )

        return len(rows)

    def read(self, source, sref, now=None):
        now = int(time.time() if now is None else now)

        with self._connection() as db:
            rows = db.execute(
                """
                SELECT payload FROM epg_events
                WHERE source=? AND sref=?
                  AND end_ts>?
                  AND begin_ts<?
                ORDER BY begin_ts
                """,
                (source, sref, now, now + self.HORIZON)
            ).fetchall()

        events = []

        for row in rows:
            try:
                event = json.loads(row[0])
                if isinstance(event, dict):
                    events.append(event)
            except (TypeError, ValueError):
                continue

        return events


    def read_now_next_bulk(self, source, refs, now=None):
        now = int(time.time() if now is None else now)

        refs = tuple(dict.fromkeys(
            ref for ref in refs if ref
        ))

        if not refs:
            return {}

        rows = []

        # One connection and one consistent read snapshot.
        # Chunked parameters support older SQLite builds.
        with self._connection() as db:
            db.execute("BEGIN")

            for offset in range(0, len(refs), 200):
                chunk = refs[offset:offset + 200]

                placeholders = ",".join(
                    "(?)" for _ in chunk
                )

                sql = f"""
                    WITH wanted(sref) AS (
                        VALUES {placeholders}
                    )
                    SELECT
                        w.sref,
                        st.updated_at,

                        (
                            SELECT e.payload
                            FROM epg_events e
                            WHERE e.source=?
                              AND e.sref=w.sref
                              AND e.begin_ts<=?
                              AND e.end_ts>?
                            ORDER BY e.begin_ts DESC
                            LIMIT 1
                        ),

                        (
                            SELECT e.payload
                            FROM epg_events e
                            WHERE e.source=?
                              AND e.sref=w.sref
                              AND e.begin_ts>?
                              AND e.begin_ts<?
                            ORDER BY e.begin_ts
                            LIMIT 1
                        )

                    FROM wanted w

                    LEFT JOIN epg_state st
                      ON st.source=?
                     AND st.sref=w.sref
                """

                params = (
                    *chunk,
                    source, now, now,
                    source, now, now + self.HORIZON,
                    source,
                )

                rows.extend(
                    db.execute(sql, params).fetchall()
                )

        result = {}

        for ref, updated, now_payload, next_payload in rows:
            events = []

            for payload in (now_payload, next_payload):
                if payload is None:
                    continue

                try:
                    event = json.loads(payload)

                    if isinstance(event, dict):
                        events.append(event)

                except (TypeError, ValueError):
                    continue

            current, upcoming = self.now_next(
                events, now
            )

            if current is not None:
                current["sref"] = ref

            if upcoming is not None:
                upcoming["sref"] = ref

            age = (
                None if updated is None
                else now - updated
            )

            result[ref] = (
                current, upcoming, age
            )

        return result

    def age(self, source, sref, now=None):
        now = int(time.time() if now is None else now)

        with self._connection() as db:
            row = db.execute(
                """
                SELECT updated_at FROM epg_state
                WHERE source=? AND sref=?
                """,
                (source, sref)
            ).fetchone()

        if not row:
            return None

        return now - row[0]

    def needs_refresh(self, source, sref, now=None):
        now = int(time.time() if now is None else now)
        age = self.age(source, sref, now)

        if age is None or age < 0 or age >= self.TTL:
            return True

        events = self.read(source, sref, now)
        current, upcoming = self.now_next(events, now)

        return current is None or upcoming is None

    @staticmethod
    def now_next(events, now=None):
        now = time.time() if now is None else now
        current, upcoming = None, None

        for event in events or []:
            try:
                begin = int(event.get("begin_timestamp") or 0)
                duration = int(event.get("duration_sec") or 0)
            except (TypeError, ValueError, OverflowError):
                continue

            if begin <= 0 or duration <= 0:
                continue

            if begin <= now < begin + duration:
                if current is None or begin > current["begin_timestamp"]:
                    current = dict(event)
                    current["begin_timestamp"] = begin
                    current["duration_sec"] = duration
                    current["_progress"] = max(
                        0.0, min(1.0, (now - begin) / duration)
                    )

            elif begin > now:
                if upcoming is None or begin < upcoming["begin_timestamp"]:
                    upcoming = dict(event)
                    upcoming["begin_timestamp"] = begin
                    upcoming["duration_sec"] = duration

        return current, upcoming

    def cleanup(self, now=None):
        now = int(time.time() if now is None else now)

        with self._connection() as db:
            result = db.execute(
                "DELETE FROM epg_events WHERE end_ts<=?",
                (now,)
            )

            removed = result.rowcount

            db.execute("""
                DELETE FROM epg_state
                WHERE NOT EXISTS (
                    SELECT 1 FROM epg_events
                    WHERE epg_events.source=epg_state.source
                    AND epg_events.sref=epg_state.sref
                )
            """)

        return removed

    def stats(self):
        with self._connection() as db:
            events = db.execute(
                "SELECT COUNT(*) FROM epg_events"
            ).fetchone()[0]

            services = db.execute(
                "SELECT COUNT(*) FROM epg_state"
            ).fetchone()[0]

        return {
            "events": events,
            "services": services,
            "db_bytes": os.path.getsize(self.path)
        }

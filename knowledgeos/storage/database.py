"""SQLite database for activity segment storage."""

from __future__ import annotations

import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.Lock()
        self._run_migrations()

    def _run_migrations(self) -> None:
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version TEXT PRIMARY KEY, applied_at TEXT DEFAULT (datetime('now')))"
        )
        applied = {
            row["version"]
            for row in self._conn.execute("SELECT version FROM schema_migrations")
        }

        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = sql_file.stem
            if version in applied:
                continue
            log.info("Applying migration %s", version)
            self._conn.executescript(sql_file.read_text())
            self._conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)", (version,)
            )
            self._conn.commit()

    def insert_segment(
        self,
        *,
        app_name: str,
        app_bundle_id: str,
        window_title: str | None = None,
        url: str | None = None,
        url_domain: str | None = None,
        is_idle: bool = False,
        is_excluded: bool = False,
        project_hint: str | None = None,
        file_path: str | None = None,
    ) -> int:
        now = _now()
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO activity_segments
                   (start_time, app_name, app_bundle_id, window_title,
                    url, url_domain, is_idle, is_excluded, project_hint, file_path)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    now,
                    app_name,
                    app_bundle_id,
                    window_title,
                    url,
                    url_domain,
                    int(is_idle),
                    int(is_excluded),
                    project_hint,
                    file_path,
                ),
            )
            self._conn.commit()
            segment_id = cur.lastrowid
        log.info(
            "New segment #%d: %s — %s", segment_id, app_name, window_title or "(none)"
        )
        return segment_id

    def close_segment(self, segment_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE activity_segments SET end_time = ? WHERE id = ?",
                (_now(), segment_id),
            )
            self._conn.commit()
        log.debug("Closed segment #%d", segment_id)

    def get_active_segment(self) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM activity_segments WHERE end_time IS NULL "
                "ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def extend_segment(self, segment_id: int) -> None:
        """Touch the segment to indicate it's still active. No schema change needed —
        the segment stays open (end_time remains NULL) and its duration grows."""
        log.debug("Extending segment #%d", segment_id)

    def get_segments_for_date(self, date: str) -> list[dict]:
        """Get all segments for a given date (YYYY-MM-DD).

        Timestamps are stored as ISO 8601 UTC (e.g. 2026-04-11T10:30:00Z).
        String comparison works because the format sorts lexicographically.
        """
        start = f"{date}T00:00:00Z"
        end = f"{date}T23:59:59Z"
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM activity_segments "
                "WHERE start_time >= ? AND start_time <= ? "
                "ORDER BY start_time",
                (start, end),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_segments_in_range(
        self, start: str, end: str
    ) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM activity_segments "
                "WHERE start_time >= ? AND (end_time <= ? OR end_time IS NULL) "
                "ORDER BY start_time",
                (start, end),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_unprocessed_segments(self) -> list[dict]:
        """Return closed, non-idle, non-excluded segments without an extracted_content row."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT s.* FROM activity_segments s
                   LEFT JOIN extracted_content ec ON ec.segment_id = s.id
                   WHERE s.end_time IS NOT NULL
                     AND s.is_idle = 0
                     AND s.is_excluded = 0
                     AND ec.id IS NULL
                   ORDER BY s.start_time"""
            ).fetchall()
        return [dict(r) for r in rows]

    def insert_extraction(
        self,
        segment_id: int,
        content_type: str,
        title: str | None,
        body: str | None,
        metadata_json: str | None,
        extraction_status: str,
    ) -> int:
        """Insert a row into extracted_content and return its id."""
        now = _now()
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO extracted_content
                   (segment_id, content_type, title, body, metadata_json,
                    extraction_status, extracted_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (segment_id, content_type, title, body, metadata_json, extraction_status, now),
            )
            self._conn.commit()
            extraction_id = cur.lastrowid
        log.debug(
            "Inserted extraction #%d for segment #%d: %s (%s)",
            extraction_id, segment_id, content_type, extraction_status,
        )
        return extraction_id

    def insert_screenshot(
        self,
        *,
        segment_id: int,
        file_path: str,
        ocr_text: str | None = None,
        width: int = 0,
        height: int = 0,
        file_size_bytes: int = 0,
    ) -> int:
        """Insert a row into the screenshots table and return its id."""
        now = _now()
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO screenshots
                   (segment_id, file_path, ocr_text, width, height,
                    file_size_bytes, captured_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (segment_id, file_path, ocr_text, width, height, file_size_bytes, now),
            )
            self._conn.commit()
            screenshot_id = cur.lastrowid
        log.info("Saved screenshot #%d for segment #%d", screenshot_id, segment_id)
        return screenshot_id

    def search_segments(self, query: str, limit: int = 50) -> list[dict]:
        """Full-text search across segments and their extracted content.

        Uses LIKE-based search across activity_segments joined with extracted_content.
        Searches in: window_title, url, extracted_content.title, extracted_content.body.
        Returns segments with their extraction data joined.
        """
        pattern = f"%{query}%"
        with self._lock:
            rows = self._conn.execute(
                """SELECT DISTINCT s.*, ec.content_type, ec.title AS content_title,
                          ec.body AS content_body, ec.metadata_json
                   FROM activity_segments s
                   LEFT JOIN extracted_content ec ON ec.segment_id = s.id
                   WHERE s.window_title LIKE ? OR s.url LIKE ?
                         OR ec.title LIKE ? OR ec.body LIKE ?
                   ORDER BY s.start_time DESC LIMIT ?""",
                (pattern, pattern, pattern, pattern, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_segment_with_content(self, segment_id: int) -> dict | None:
        """Get a single segment with its extracted content and screenshots."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM activity_segments WHERE id = ?", (segment_id,)
            ).fetchone()
            if row is None:
                return None
            segment = dict(row)

            ec_row = self._conn.execute(
                "SELECT * FROM extracted_content WHERE segment_id = ?", (segment_id,)
            ).fetchone()
            segment["extraction"] = dict(ec_row) if ec_row else None

            sc_rows = self._conn.execute(
                "SELECT * FROM screenshots WHERE segment_id = ? ORDER BY captured_at",
                (segment_id,),
            ).fetchall()
            segment["screenshots"] = [dict(r) for r in sc_rows]
        return segment

    def get_segments_for_date_with_content(self, date: str) -> list[dict]:
        """Get all segments for a date, each with its extraction data attached.

        Returns list of dicts, each segment dict has an extra "extraction" key
        with the extracted_content row (or None if not yet extracted).
        """
        segments = self.get_segments_for_date(date)
        if not segments:
            return segments
        seg_ids = [s["id"] for s in segments]
        placeholders = ",".join("?" for _ in seg_ids)
        with self._lock:
            ec_rows = self._conn.execute(
                f"SELECT * FROM extracted_content WHERE segment_id IN ({placeholders})",
                seg_ids,
            ).fetchall()
        ec_by_seg = {row["segment_id"]: dict(row) for row in ec_rows}
        for seg in segments:
            seg["extraction"] = ec_by_seg.get(seg["id"])
        return segments

    def insert_highlight(
        self,
        *,
        highlighted_text: str,
        source_app: str | None = None,
        source_url: str | None = None,
        source_title: str | None = None,
        segment_id: int | None = None,
    ) -> int:
        """Insert a highlight/bookmark and return its id."""
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO highlights
                   (segment_id, highlighted_text, source_app, source_url, source_title)
                   VALUES (?, ?, ?, ?, ?)""",
                (segment_id, highlighted_text, source_app, source_url, source_title),
            )
            self._conn.commit()
            highlight_id = cur.lastrowid
        log.info("Inserted highlight #%d", highlight_id)
        return highlight_id

    def get_highlights(self, limit: int = 50) -> list[dict]:
        """Get recent highlights, newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM highlights ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_available_dates(self, limit: int = 90) -> list[str]:
        """Return list of dates that have segments (for the date picker)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT substr(start_time, 1, 10) AS date "
                "FROM activity_segments ORDER BY date DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [row["date"] for row in rows]

    def get_old_screenshots(self, cutoff: str) -> list[dict]:
        """Return screenshots captured before the cutoff timestamp."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM screenshots WHERE captured_at < ?",
                (cutoff,),
            ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()

"""Flask web backend for the KnowledgeOS Timeline UI."""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request

from knowledgeos.storage.database import Database

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Browser / IDE / communication bundle-id patterns
# ---------------------------------------------------------------------------

_BROWSER_KEYWORDS = ("chrome", "safari", "firefox", "arc")
_IDE_KEYWORDS = ("vscode", "cursor", "todesktop", "xcode")
_COMM_KEYWORDS = ("slack", "whatsapp", "telegram", "discord", "messages", "zoom")


def _is_browser(bundle_id: str) -> bool:
    bid = (bundle_id or "").lower()
    return any(kw in bid for kw in _BROWSER_KEYWORDS)


def _is_ide(bundle_id: str) -> bool:
    bid = (bundle_id or "").lower()
    return any(kw in bid for kw in _IDE_KEYWORDS)


def _is_communication(bundle_id: str) -> bool:
    bid = (bundle_id or "").lower()
    return any(kw in bid for kw in _COMM_KEYWORDS)


def _categorize(bundle_id: str, is_idle: bool) -> str:
    if is_idle:
        return "idle"
    if _is_browser(bundle_id):
        return "browser"
    if _is_ide(bundle_id):
        return "ide"
    if _is_communication(bundle_id):
        return "communication"
    return "other"


def _normalize_url(url: str) -> str:
    """Keep scheme + netloc + path, strip query and fragment."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def _grouping_key(seg: dict) -> str:
    if seg.get("is_idle"):
        return "__idle__"
    bundle = seg.get("app_bundle_id") or ""
    if _is_browser(bundle):
        url = seg.get("url")
        if url:
            return f"{bundle}::{_normalize_url(url)}"
        return f"{bundle}::{seg.get('window_title') or ''}"
    return f"{bundle}::{seg.get('window_title') or ''}"


def _make_label(key: str, seg: dict) -> str:
    """Build a human-readable label for an activity group."""
    if key == "__idle__":
        return "Idle"

    bundle = seg.get("app_bundle_id") or ""

    # Browser: "{domain}{path}" with www. stripped, path truncated
    if _is_browser(bundle):
        url = seg.get("url")
        if url:
            parsed = urlparse(url)
            domain = parsed.netloc.removeprefix("www.")
            path = parsed.path.rstrip("/")
            label = f"{domain}{path}"
            if len(label) > 60:
                label = label[:57] + "..."
            return label
        return seg.get("window_title") or seg.get("app_name") or bundle

    # IDE: parse "file — project — IDE" (em-dash U+2014)
    if _is_ide(bundle):
        title = seg.get("window_title") or ""
        parts = [p.strip() for p in title.split("\u2014")]
        if len(parts) >= 2:
            return f"{parts[0]} \u2014 {parts[1]}"
        return title or seg.get("app_name") or bundle

    # Other
    return seg.get("window_title") or seg.get("app_name") or bundle


def _parse_time(ts: str) -> datetime:
    """Parse an ISO-8601 timestamp like '2026-04-12T09:00:00Z'."""
    # Handle both 'Z' suffix and '+00:00'
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts)


def _segment_duration(seg: dict) -> float:
    """Duration in seconds; 0 if end_time is missing."""
    start = seg.get("start_time")
    end = seg.get("end_time")
    if not start or not end:
        return 0.0
    return max(0.0, (_parse_time(end) - _parse_time(start)).total_seconds())


def _floor_30(minutes: int) -> int:
    """Floor to nearest 30-minute boundary."""
    return (minutes // 30) * 30


def _ceil_30(minutes: int) -> int:
    """Ceil to nearest 30-minute boundary."""
    return math.ceil(minutes / 30) * 30


def _group_segments_into_activities(
    segments: list[dict], db: Database
) -> dict:
    """Group segments into activity rows for the swimlane timeline.

    Returns the full response dict with date, time_range, and activities.
    """
    if not segments:
        return {
            "date": "",
            "time_range": {"start": "00:00", "end": "23:59"},
            "activities": [],
        }

    # --- Group by key --------------------------------------------------------
    groups: dict[str, list[dict]] = defaultdict(list)
    for seg in segments:
        key = _grouping_key(seg)
        groups[key].append(seg)

    # --- Build activity dicts ------------------------------------------------
    activities: list[dict] = []
    for key, segs in groups.items():
        # Sort segments by start_time
        segs.sort(key=lambda s: s.get("start_time") or "")

        first = segs[0]
        bundle = first.get("app_bundle_id") or ""
        is_idle = bool(first.get("is_idle"))

        # Total duration
        total_dur = sum(_segment_duration(s) for s in segs)

        # Segments list for output
        seg_list = [
            {
                "id": s["id"],
                "start_time": s.get("start_time"),
                "end_time": s.get("end_time"),
                "window_title": s.get("window_title"),
            }
            for s in segs
        ]

        # Extraction: prefer the longest segment, or first with extraction_status complete
        best_seg = None
        complete_seg = None
        longest_dur = -1.0
        for s in segs:
            dur = _segment_duration(s)
            if dur > longest_dur:
                longest_dur = dur
                best_seg = s
            ext = s.get("extraction")
            if ext and ext.get("extraction_status") == "complete" and complete_seg is None:
                complete_seg = s

        extraction = None
        target_seg = complete_seg or best_seg
        if target_seg:
            ext = target_seg.get("extraction")
            if ext:
                extraction = {
                    "content_type": ext.get("content_type"),
                    "title": ext.get("title"),
                    "body": ext.get("body"),
                    "metadata_json": ext.get("metadata_json"),
                }

        activities.append(
            {
                "id": key,
                "label": _make_label(key, first),
                "app_name": first.get("app_name"),
                "app_bundle_id": bundle,
                "category": _categorize(bundle, is_idle),
                "total_duration_seconds": int(total_dur),
                "segments": seg_list,
                "extraction": extraction,
            }
        )

    # --- Sort: by first segment start_time, idle always last -----------------
    def _sort_key(act: dict) -> tuple:
        is_idle = 1 if act["category"] == "idle" else 0
        first_start = act["segments"][0]["start_time"] or ""
        return (is_idle, first_start)

    activities.sort(key=_sort_key)

    # --- Compute time_range --------------------------------------------------
    all_starts = [
        _parse_time(s.get("start_time"))
        for seg_group in groups.values()
        for s in seg_group
        if s.get("start_time")
    ]
    all_ends = [
        _parse_time(s.get("end_time"))
        for seg_group in groups.values()
        for s in seg_group
        if s.get("end_time")
    ]

    earliest = min(all_starts) if all_starts else None
    latest = max(all_ends) if all_ends else None

    if earliest and latest:
        # 30 min before earliest, floored to 30-min boundary
        start_minutes = earliest.hour * 60 + earliest.minute - 30
        start_minutes = max(0, _floor_30(start_minutes))
        # 30 min after latest, ceiled to 30-min boundary
        end_minutes = latest.hour * 60 + latest.minute + 30
        end_minutes = min(24 * 60, _ceil_30(end_minutes))
        range_start = f"{start_minutes // 60:02d}:{start_minutes % 60:02d}"
        range_end = f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"
    else:
        range_start = "00:00"
        range_end = "23:59"

    # Date from first segment
    first_start_str = segments[0].get("start_time", "")
    date_str = first_start_str[:10] if first_start_str else ""

    return {
        "date": date_str,
        "time_range": {"start": range_start, "end": range_end},
        "activities": activities,
    }

_HERE = Path(__file__).resolve().parent


def create_app(db: Database) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        static_folder=str(_HERE / "static"),
        template_folder=str(_HERE / "templates"),
    )

    # --- HTML -----------------------------------------------------------------

    @app.route("/")
    def index():
        return render_template("index.html")

    # --- API ------------------------------------------------------------------

    @app.route("/api/timeline")
    def api_timeline():
        date = request.args.get("date")
        if date is None:
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            segments = db.get_segments_for_date_with_content(date)
        except Exception:
            log.exception("Failed to fetch segments for date %s", date)
            return jsonify({"error": "Failed to fetch segments"}), 500
        result = _group_segments_into_activities(segments, db)
        result["date"] = date
        return jsonify(result)

    @app.route("/api/segments")
    def api_segments():
        date = request.args.get("date")
        if date is None:
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            segments = db.get_segments_for_date_with_content(date)
        except Exception:
            log.exception("Failed to fetch segments for date %s", date)
            return jsonify({"error": "Failed to fetch segments"}), 500
        return jsonify({"date": date, "segments": segments})

    @app.route("/api/segments/<int:segment_id>")
    def api_segment_detail(segment_id: int):
        try:
            segment = db.get_segment_with_content(segment_id)
        except Exception:
            log.exception("Failed to fetch segment %d", segment_id)
            return jsonify({"error": "Failed to fetch segment"}), 500
        if segment is None:
            return jsonify({"error": "Segment not found"}), 404
        return jsonify({"segment": segment})

    @app.route("/api/search")
    def api_search():
        query = request.args.get("q", "").strip()
        if not query:
            return jsonify({"query": "", "results": []})
        try:
            results = db.search_segments(query)
        except Exception:
            log.exception("Search failed for query %r", query)
            return jsonify({"error": "Search failed"}), 500
        return jsonify({"query": query, "results": results})

    @app.route("/api/highlights")
    def api_highlights():
        try:
            highlights = db.get_highlights()
        except Exception:
            log.exception("Failed to fetch highlights")
            return jsonify({"error": "Failed to fetch highlights"}), 500
        return jsonify({"highlights": highlights})

    @app.route("/api/dates")
    def api_dates():
        try:
            dates = db.get_available_dates()
        except Exception:
            log.exception("Failed to fetch available dates")
            return jsonify({"error": "Failed to fetch dates"}), 500
        return jsonify({"dates": dates})

    # --- Error handlers -------------------------------------------------------

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(500)
    def server_error(_e):
        return jsonify({"error": "Internal server error"}), 500

    return app

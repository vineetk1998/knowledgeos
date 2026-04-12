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


def _extract_domain(url: str | None) -> str | None:
    """Parse URL and return netloc with www. stripped. Return None if no URL."""
    if not url:
        return None
    parsed = urlparse(url)
    netloc = parsed.netloc or ""
    return netloc.removeprefix("www.") or None


import re
import unicodedata

_INVISIBLE_RE = re.compile(
    r"[\u200e\u200f\u200b\u200c\u200d\u2028\u2029\ufeff\u00ad"
    r"\u2060\u2061\u2062\u2063\u2064\u206a-\u206f\ufff9-\ufffb]"
)


def _normalize_title(title: str | None, app_name: str | None = None) -> str | None:
    """Clean a window title for grouping.

    Strips invisible Unicode characters, control chars, excess whitespace.
    Returns None if the title is empty or is just the app name (no real info).
    """
    if not title:
        return None
    # Strip invisible Unicode (LTR marks, zero-width spaces, etc.)
    cleaned = _INVISIBLE_RE.sub("", title)
    # Strip Unicode control category chars
    cleaned = "".join(c for c in cleaned if unicodedata.category(c)[0] != "C")
    cleaned = cleaned.strip()
    if not cleaned:
        return None
    # If title is just the app name repeated, treat as empty
    if app_name and cleaned.lower() in (app_name.lower(), "untitled", ""):
        return None
    return cleaned


def _parent_key(seg: dict, group_by: str = "domain") -> str:
    """Level-1 grouping key.

    group_by="domain": browsers grouped by domain, others by app.
    group_by="app": everything grouped by app (bundle_id).
    """
    if seg.get("is_idle"):
        return "__idle__"
    bundle = seg.get("app_bundle_id") or ""
    if group_by == "app":
        return bundle
    # domain mode
    if _is_browser(bundle):
        domain = _extract_domain(seg.get("url"))
        if domain:
            return f"{bundle}::{domain}"
        return bundle
    return bundle


def _child_key(seg: dict) -> str | None:
    """Level-2 grouping key within a parent."""
    if seg.get("is_idle"):
        return None
    bundle = seg.get("app_bundle_id") or ""
    app_name = seg.get("app_name")
    if _is_browser(bundle):
        url = seg.get("url")
        if url:
            return f"{bundle}::{_normalize_url(url)}"
        return None
    # Non-browser: group by normalized window title
    title = _normalize_title(seg.get("window_title"), app_name)
    if not title:
        return None  # empty/meaningless title folds into parent
    return f"{bundle}::{title}"


def _make_parent_label(key: str, seg: dict) -> str:
    """Build a human-readable label for a parent (Level-1) group."""
    if key == "__idle__":
        return "Idle"
    bundle = seg.get("app_bundle_id") or ""
    if _is_browser(bundle) and "::" in key:
        # key is "{bundle_id}::{domain}" — return just the domain
        return key.split("::", 1)[1]
    # Non-browser or browser without URL: app name
    return seg.get("app_name") or bundle


def _make_child_label(key: str, seg: dict) -> str:
    """Build a human-readable label for a child (Level-2) group."""
    bundle = seg.get("app_bundle_id") or ""
    app_name = seg.get("app_name")
    if _is_browser(bundle):
        url = seg.get("url")
        if url:
            parsed = urlparse(url)
            path = parsed.path.rstrip("/") or "/"
            if len(path) > 50:
                path = path[:47] + "..."
            return path
        return _normalize_title(seg.get("window_title"), app_name) or app_name or bundle
    if _is_ide(bundle):
        title = _normalize_title(seg.get("window_title"), app_name) or ""
        parts = [p.strip() for p in title.split("\u2014")]
        if len(parts) >= 2:
            return f"{parts[0]} \u2014 {parts[1]}"
        return title or app_name or bundle
    # Other
    return _normalize_title(seg.get("window_title"), app_name) or app_name or bundle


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


def _pick_extraction(segs: list[dict]) -> dict | None:
    """Pick the best extraction from a list of raw segments."""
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

    target_seg = complete_seg or best_seg
    if target_seg:
        ext = target_seg.get("extraction")
        if ext:
            return {
                "content_type": ext.get("content_type"),
                "title": ext.get("title"),
                "body": ext.get("body"),
                "metadata_json": ext.get("metadata_json"),
            }
    return None


def _build_seg_list(segs: list[dict]) -> list[dict]:
    """Build the compact segment list for the API response."""
    return [
        {
            "id": s["id"],
            "start_time": s.get("start_time"),
            "end_time": s.get("end_time"),
            "window_title": s.get("window_title"),
        }
        for s in segs
    ]


def _group_segments_into_activities(
    segments: list[dict], db: Database, *, group_by: str = "domain"
) -> dict:
    """Group segments into hierarchical activity rows for the swimlane timeline.

    group_by="domain": browsers grouped by domain, others by app (default).
    group_by="app": everything grouped by app.

    Two-level grouping: parent with expandable children.
    Returns the full response dict with date, time_range, and activities.
    """
    if not segments:
        return {
            "date": "",
            "time_range": {"start": "00:00", "end": "23:59"},
            "activities": [],
        }

    # --- Pass 1: Group by parent_key, then child_key within each parent ------
    # parent_key -> child_key -> list[raw_segment]
    parent_groups: dict[str, dict[str | None, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    # Keep track of first segment seen per parent for label generation
    parent_first_seg: dict[str, dict] = {}

    for seg in segments:
        pk = _parent_key(seg, group_by=group_by)
        ck = _child_key(seg)
        parent_groups[pk][ck].append(seg)
        if pk not in parent_first_seg:
            parent_first_seg[pk] = seg

    # --- Pass 2: Build activity dicts with children --------------------------
    activities: list[dict] = []
    for pk, children_map in parent_groups.items():
        first_seg = parent_first_seg[pk]
        bundle = first_seg.get("app_bundle_id") or ""
        is_idle = bool(first_seg.get("is_idle"))

        # Collect ALL segments across all children for the parent
        all_parent_segs: list[dict] = []
        for child_segs in children_map.values():
            all_parent_segs.extend(child_segs)
        all_parent_segs.sort(key=lambda s: s.get("start_time") or "")

        total_dur = sum(_segment_duration(s) for s in all_parent_segs)

        # Build children array
        children: list[dict] = []
        unique_child_keys = [ck for ck in children_map if ck is not None]

        # Only build children if >1 unique child key and not idle
        if len(unique_child_keys) > 1 and not is_idle:
            for ck in unique_child_keys:
                child_segs = children_map[ck]
                child_segs.sort(key=lambda s: s.get("start_time") or "")
                child_first = child_segs[0]
                child_dur = sum(_segment_duration(s) for s in child_segs)
                children.append(
                    {
                        "id": ck,
                        "label": _make_child_label(ck, child_first),
                        "app_name": child_first.get("app_name"),
                        "app_bundle_id": child_first.get("app_bundle_id") or "",
                        "category": _categorize(
                            child_first.get("app_bundle_id") or "", False
                        ),
                        "total_duration_seconds": int(child_dur),
                        "segments": _build_seg_list(child_segs),
                        "extraction": _pick_extraction(child_segs),
                    }
                )
            # Sort children by first segment start_time
            children.sort(
                key=lambda c: c["segments"][0]["start_time"] if c["segments"] else ""
            )

        activity: dict = {
            "id": pk,
            "label": _make_parent_label(pk, first_seg),
            "app_name": first_seg.get("app_name"),
            "app_bundle_id": bundle,
            "category": _categorize(bundle, is_idle),
            "total_duration_seconds": int(total_dur),
            "segments": _build_seg_list(all_parent_segs),
            "extraction": _pick_extraction(all_parent_segs),
        }
        if children:
            activity["children"] = children

        activities.append(activity)

    # --- Sort: by first segment start_time, idle always last -----------------
    def _sort_key(act: dict) -> tuple:
        is_idle = 1 if act["category"] == "idle" else 0
        first_start = act["segments"][0]["start_time"] or "" if act["segments"] else ""
        return (is_idle, first_start)

    activities.sort(key=_sort_key)

    # --- Compute time_range --------------------------------------------------
    all_starts = [
        _parse_time(s.get("start_time"))
        for s in segments
        if s.get("start_time")
    ]
    all_ends = [
        _parse_time(s.get("end_time"))
        for s in segments
        if s.get("end_time")
    ]

    earliest = min(all_starts) if all_starts else None
    latest = max(all_ends) if all_ends else None

    if earliest and latest:
        # Convert to local time for display
        earliest_local = earliest.astimezone()
        latest_local = latest.astimezone()
        # 30 min before earliest, floored to 30-min boundary
        start_minutes = earliest_local.hour * 60 + earliest_local.minute - 30
        start_minutes = max(0, _floor_30(start_minutes))
        # 30 min after latest, ceiled to 30-min boundary
        end_minutes = latest_local.hour * 60 + latest_local.minute + 30
        end_minutes = min(24 * 60, _ceil_30(end_minutes))
        # Ensure end > start
        if end_minutes <= start_minutes:
            end_minutes = min(start_minutes + 60, 24 * 60)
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
        group_by = request.args.get("group_by", "domain")  # "app" | "domain"
        try:
            segments = db.get_segments_for_date_with_content(date)
        except Exception:
            log.exception("Failed to fetch segments for date %s", date)
            return jsonify({"error": "Failed to fetch segments"}), 500
        result = _group_segments_into_activities(segments, db, group_by=group_by)
        result["date"] = date
        result["group_by"] = group_by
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

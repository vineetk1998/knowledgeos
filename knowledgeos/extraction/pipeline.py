"""Extraction queue and background worker.

Polls the database for closed segments that haven't been processed yet,
runs the appropriate extractor, and stores the result.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone

from knowledgeos.extraction.base import BaseExtractor, ExtractionResult
from knowledgeos.storage.database import Database

log = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 10


def _segment_duration_seconds(segment: dict) -> float:
    """Compute segment duration in seconds, or 0 if times are missing."""
    start = segment.get("start_time")
    end = segment.get("end_time")
    if not start or not end:
        return 0.0
    try:
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        t0 = datetime.strptime(start, fmt).replace(tzinfo=timezone.utc)
        t1 = datetime.strptime(end, fmt).replace(tzinfo=timezone.utc)
        return max((t1 - t0).total_seconds(), 0.0)
    except (ValueError, TypeError):
        return 0.0


class ExtractionPipeline:
    """Background worker that extracts content from closed activity segments."""

    def __init__(self, db: Database, config: dict) -> None:
        self._db = db
        self._config = config
        self._extractors: list[BaseExtractor] = []
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._min_duration: float = (
            config.get("extraction", {}).get("min_segment_duration_seconds", 5)
        )

    def register_extractor(self, extractor: BaseExtractor) -> None:
        """Register an extractor. First match wins during processing."""
        self._extractors.append(extractor)
        log.info("Registered extractor: %s", type(extractor).__name__)

    def start(self) -> None:
        """Start the background worker thread."""
        if self._thread is not None and self._thread.is_alive():
            log.warning("Extraction pipeline already running")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="extraction-pipeline", daemon=True
        )
        self._thread.start()
        log.info("Extraction pipeline started")

    def stop(self) -> None:
        """Signal the worker to stop and wait for it to finish."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
        log.info("Extraction pipeline stopped")

    def _run(self) -> None:
        """Main loop: poll for unprocessed segments and extract."""
        while not self._stop_event.is_set():
            try:
                segments = self._db.get_unprocessed_segments()
                for segment in segments:
                    if self._stop_event.is_set():
                        break
                    self._process_segment(segment)
            except Exception:
                log.error("Extraction pipeline tick failed", exc_info=True)
            self._stop_event.wait(timeout=POLL_INTERVAL_SECONDS)

    def _process_segment(self, segment: dict) -> None:
        """Run extractors on a single segment."""
        segment_id = segment["id"]

        # Skip segments that are too short
        duration = _segment_duration_seconds(segment)
        if duration < self._min_duration:
            self._db.insert_extraction(
                segment_id=segment_id,
                content_type="metadata_only",
                title=None,
                body=None,
                metadata_json=json.dumps({"reason": "too_short", "duration": duration}),
                extraction_status="skipped",
            )
            return

        # Try each registered extractor in order (first successful match wins).
        # If an extractor matches but fails, continue to the next one.
        any_matched = False
        last_failed_result: ExtractionResult | None = None

        for extractor in self._extractors:
            try:
                if not extractor.can_handle(segment):
                    continue

                any_matched = True
                result: ExtractionResult = extractor.extract(segment)

                if result.success:
                    self._db.insert_extraction(
                        segment_id=segment_id,
                        content_type=result.content_type,
                        title=result.title,
                        body=result.body,
                        metadata_json=json.dumps(result.metadata) if result.metadata else None,
                        extraction_status="complete",
                    )
                    return  # first successful match wins
                else:
                    log.info(
                        "Extractor %s matched but failed for segment #%d, trying next",
                        type(extractor).__name__,
                        segment_id,
                    )
                    last_failed_result = result

            except Exception:
                log.error(
                    "Extractor %s raised on segment #%d, trying next",
                    type(extractor).__name__,
                    segment_id,
                    exc_info=True,
                )
                any_matched = True

        if any_matched:
            # All matching extractors failed
            content_type = last_failed_result.content_type if last_failed_result else "metadata_only"
            metadata = last_failed_result.metadata if last_failed_result else {}
            self._db.insert_extraction(
                segment_id=segment_id,
                content_type=content_type,
                title=None,
                body=None,
                metadata_json=json.dumps(metadata) if metadata else None,
                extraction_status="failed",
            )
        else:
            # No extractor matched at all
            self._db.insert_extraction(
                segment_id=segment_id,
                content_type="metadata_only",
                title=None,
                body=None,
                metadata_json=None,
                extraction_status="skipped",
            )

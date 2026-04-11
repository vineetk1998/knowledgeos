"""Core recording loop — polls for active window and records segments."""

from __future__ import annotations

import logging
import re
import threading
from urllib.parse import urlparse

from knowledgeos.capture.browser import get_active_tab, is_browser
from knowledgeos.capture.window import get_active_window
from knowledgeos.storage.database import Database

log = logging.getLogger(__name__)


class Observer:
    def __init__(self, db: Database, config: dict) -> None:
        self._db = db
        self._config = config
        self._stop_event = threading.Event()
        self._paused = False
        self._idle_detector = None
        self._was_idle = False

        self._excluded_apps: set[str] = set(
            config.get("recording", {}).get("excluded_apps", [])
        )
        self._excluded_url_patterns: list[re.Pattern] = [
            re.compile(p)
            for p in config.get("recording", {}).get("excluded_url_patterns", [])
        ]
        self._poll_interval: float = (
            config.get("daemon", {}).get("poll_interval_seconds", 2)
        )

    def set_idle_detector(self, idle_detector) -> None:
        self._idle_detector = idle_detector

    @property
    def is_recording(self) -> bool:
        return not self._paused and not self._stop_event.is_set()

    @property
    def is_paused(self) -> bool:
        return self._paused

    def pause(self) -> None:
        self._paused = True
        log.info("Recording paused")

    def resume(self) -> None:
        self._paused = False
        log.info("Recording resumed")

    def stop(self) -> None:
        self._stop_event.set()
        active = self._db.get_active_segment()
        if active:
            self._db.close_segment(active["id"])
        log.info("Observer stopped")

    def start(self) -> None:
        """Run the poll loop. Blocks until stop() is called."""
        log.info("Observer started (poll every %.1fs)", self._poll_interval)
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception:
                log.error("Observer tick failed", exc_info=True)
            self._stop_event.wait(timeout=self._poll_interval)

    def _tick(self) -> None:
        if self._paused or not self._config.get("enabled", True):
            return

        # Check idle state
        if self._idle_detector and self._idle_detector.is_idle:
            if not self._was_idle:
                self._transition_to_idle()
            return
        elif self._was_idle:
            self._transition_from_idle()

        window = get_active_window()
        if window is None:
            return

        # Check if app is excluded
        is_excluded = window.app_bundle_id in self._excluded_apps

        # Get browser tab info if applicable
        url = None
        url_domain = None
        if not is_excluded and is_browser(window.app_bundle_id):
            tab = get_active_tab(window.app_bundle_id)
            if tab:
                url = tab.url
                url_domain = urlparse(tab.url).netloc if tab.url else None
                window_title = tab.title or window.window_title

                # Check URL exclusion patterns
                if url and any(p.search(url) for p in self._excluded_url_patterns):
                    is_excluded = True
                    url = None
                    url_domain = None
            else:
                window_title = window.window_title
        else:
            window_title = window.window_title

        # Compare with current active segment
        active = self._db.get_active_segment()
        if active and self._is_same_activity(active, window, window_title, url):
            self._db.extend_segment(active["id"])
            return

        # Different activity — close old, open new
        if active:
            self._db.close_segment(active["id"])

        self._db.insert_segment(
            app_name=window.app_name,
            app_bundle_id=window.app_bundle_id,
            window_title=window_title if not is_excluded else None,
            url=url if not is_excluded else None,
            url_domain=url_domain if not is_excluded else None,
            is_excluded=is_excluded,
        )

    def _is_same_activity(
        self, segment: dict, window, window_title: str, url: str | None
    ) -> bool:
        return (
            segment["app_bundle_id"] == window.app_bundle_id
            and segment["window_title"] == window_title
            and segment["url"] == url
        )

    def _transition_to_idle(self) -> None:
        log.info("User went idle")
        self._was_idle = True
        active = self._db.get_active_segment()
        if active:
            self._db.close_segment(active["id"])
        self._db.insert_segment(
            app_name="System",
            app_bundle_id="com.apple.systemidle",
            window_title="Idle",
            is_idle=True,
        )

    def _transition_from_idle(self) -> None:
        log.info("User returned from idle")
        self._was_idle = False
        active = self._db.get_active_segment()
        if active:
            self._db.close_segment(active["id"])

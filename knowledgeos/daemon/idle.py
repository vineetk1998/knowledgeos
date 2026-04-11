"""Idle detection via keyboard and mouse activity monitoring."""

from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)


class IdleDetector:
    def __init__(self, threshold_seconds: int = 300) -> None:
        self._threshold = threshold_seconds
        self._last_activity = time.monotonic()
        self._mouse_listener = None
        self._keyboard_listener = None
        self._running = False

    def _on_activity(self, *args, **kwargs) -> None:
        self._last_activity = time.monotonic()

    @property
    def is_idle(self) -> bool:
        return self.seconds_since_last_activity > self._threshold

    @property
    def seconds_since_last_activity(self) -> float:
        return time.monotonic() - self._last_activity

    def start(self) -> None:
        try:
            from pynput import keyboard, mouse

            self._mouse_listener = mouse.Listener(
                on_move=self._on_activity,
                on_click=self._on_activity,
                on_scroll=self._on_activity,
            )
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_activity,
            )
            self._mouse_listener.daemon = True
            self._keyboard_listener.daemon = True
            self._mouse_listener.start()
            self._keyboard_listener.start()
            self._running = True
            log.info("Idle detector started (threshold: %ds)", self._threshold)
        except Exception:
            log.warning(
                "Could not start idle detector — accessibility permissions may be needed",
                exc_info=True,
            )
            self._running = False

    def stop(self) -> None:
        if self._mouse_listener:
            self._mouse_listener.stop()
        if self._keyboard_listener:
            self._keyboard_listener.stop()
        self._running = False
        log.info("Idle detector stopped")

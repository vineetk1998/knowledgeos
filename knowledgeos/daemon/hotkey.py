"""Global hotkey listener for capturing highlights from the clipboard."""

from __future__ import annotations

import logging
import threading

log = logging.getLogger(__name__)

DEFAULT_HOTKEY = "<cmd>+<shift>+h"


class HotkeyListener:
    """Listens for a global hotkey and saves the current clipboard text as a highlight."""

    def __init__(self, db, config: dict) -> None:
        self._db = db
        hotkey_combo = (
            config.get("hotkey", {}).get("highlight", DEFAULT_HOTKEY)
        )
        self._hotkey_combo = hotkey_combo
        self._listener = None
        self._thread: threading.Thread | None = None

    def _on_highlight(self) -> None:
        """Called when the hotkey is triggered."""
        try:
            clipboard_text = self._read_clipboard()
            if not clipboard_text:
                log.info("Hotkey triggered but clipboard is empty — skipping")
                return

            # Get active window info
            from knowledgeos.capture.window import get_active_window
            from knowledgeos.capture.browser import get_active_tab, is_browser

            window = get_active_window()
            app_name = window.app_name if window else None
            window_title = window.window_title if window else None
            url = None

            if window and is_browser(window.app_bundle_id):
                tab = get_active_tab(window.app_bundle_id)
                if tab:
                    url = tab.url

            # Get current active segment
            active_segment = self._db.get_active_segment()
            segment_id = active_segment["id"] if active_segment else None

            self._db.insert_highlight(
                highlighted_text=clipboard_text,
                source_app=app_name,
                source_url=url,
                source_title=window_title,
                segment_id=segment_id,
            )
            log.info(
                "Highlight saved: %.80s... (from %s)",
                clipboard_text,
                app_name or "unknown",
            )
        except Exception:
            log.error("Error handling highlight hotkey", exc_info=True)

    @staticmethod
    def _read_clipboard() -> str | None:
        """Read the current clipboard string via PyObjC."""
        try:
            from AppKit import NSPasteboard, NSPasteboardTypeString

            pasteboard = NSPasteboard.generalPasteboard()
            text = pasteboard.stringForType_(NSPasteboardTypeString)
            if text:
                return str(text).strip() or None
            return None
        except Exception:
            log.warning("Failed to read clipboard", exc_info=True)
            return None

    def start(self) -> None:
        """Start listening for the hotkey in a daemon thread."""
        try:
            from pynput.keyboard import GlobalHotKeys

            self._listener = GlobalHotKeys(
                {self._hotkey_combo: self._on_highlight}
            )
            self._listener.daemon = True
            self._listener.start()
            log.info("Hotkey listener started (%s)", self._hotkey_combo)
        except Exception:
            log.warning(
                "Could not start hotkey listener — accessibility permissions "
                "may be required",
                exc_info=True,
            )

    def stop(self) -> None:
        """Stop the hotkey listener."""
        if self._listener is not None:
            self._listener.stop()
            log.info("Hotkey listener stopped")

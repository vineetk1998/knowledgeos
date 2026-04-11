"""macOS menu bar app using rumps."""

from __future__ import annotations

import logging
import subprocess

import rumps

from knowledgeos.config import CONFIG_DIR

log = logging.getLogger(__name__)


class KnowledgeOSApp(rumps.App):
    def __init__(self, observer, idle_detector, pipeline=None) -> None:
        super().__init__("KOS", quit_button=None)
        self._observer = observer
        self._idle_detector = idle_detector
        self._pipeline = pipeline

        self._status_item = rumps.MenuItem("Status: Recording")
        self._open_timeline = rumps.MenuItem(
            "Open Timeline", callback=self._open_timeline_cb
        )
        self._toggle_item = rumps.MenuItem("Pause Recording", callback=self._toggle)
        self._open_data = rumps.MenuItem("Open Data Folder", callback=self._open_folder)
        self._quit_item = rumps.MenuItem("Quit", callback=self._quit)

        self.menu = [
            self._status_item,
            None,  # separator
            self._open_timeline,
            self._toggle_item,
            self._open_data,
            None,
            self._quit_item,
        ]

        # Update status every 5 seconds
        self._timer = rumps.Timer(self._update_status, 5)
        self._timer.start()

    def _update_status(self, _sender=None) -> None:
        if self._observer.is_paused:
            self._status_item.title = "Status: Paused"
            self.title = "KOS (paused)"
        elif self._idle_detector and self._idle_detector.is_idle:
            self._status_item.title = "Status: Idle"
            self.title = "KOS (idle)"
        elif self._observer.is_recording:
            self._status_item.title = "Status: Recording"
            self.title = "KOS"

    def _toggle(self, sender) -> None:
        if self._observer.is_paused:
            self._observer.resume()
            sender.title = "Pause Recording"
        else:
            self._observer.pause()
            sender.title = "Resume Recording"
        self._update_status()

    def _open_timeline_cb(self, _sender) -> None:
        import webbrowser

        webbrowser.open("http://127.0.0.1:5555")

    def _open_folder(self, _sender) -> None:
        subprocess.run(["open", str(CONFIG_DIR)])

    def _quit(self, _sender) -> None:
        log.info("Quit requested from menu bar")
        self._observer.stop()
        if self._pipeline:
            self._pipeline.stop()
        if self._idle_detector:
            self._idle_detector.stop()
        rumps.quit_application()

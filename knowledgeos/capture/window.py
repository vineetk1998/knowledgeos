"""Detect the frontmost application and its window title on macOS."""

from __future__ import annotations

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class ActiveWindow:
    app_name: str
    app_bundle_id: str
    window_title: str
    pid: int


def get_active_window() -> ActiveWindow | None:
    """Return info about the currently active window, or None on failure."""
    try:
        from AppKit import NSWorkspace
        from Quartz import (
            CGWindowListCopyWindowInfo,
            kCGNullWindowID,
            kCGWindowListOptionOnScreenOnly,
        )

        workspace = NSWorkspace.sharedWorkspace()
        active_app = workspace.frontmostApplication()
        if active_app is None:
            return None

        app_name = active_app.localizedName() or ""
        bundle_id = active_app.bundleIdentifier() or ""
        pid = active_app.processIdentifier()

        window_title = ""
        windows = CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly, kCGNullWindowID
        )
        if windows:
            for window in windows:
                if window.get("kCGWindowOwnerPID") != pid:
                    continue
                if window.get("kCGWindowLayer", -1) != 0:
                    continue
                title = window.get("kCGWindowName", "")
                if title:
                    window_title = title
                    break

        return ActiveWindow(
            app_name=app_name,
            app_bundle_id=bundle_id,
            window_title=window_title,
            pid=pid,
        )
    except Exception:
        log.warning("Failed to get active window", exc_info=True)
        return None

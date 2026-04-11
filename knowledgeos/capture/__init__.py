"""Capture layer — active window, browser tabs, screenshots."""

from knowledgeos.capture.browser import BrowserTab, get_active_tab, is_browser
from knowledgeos.capture.window import ActiveWindow, get_active_window

__all__ = [
    "ActiveWindow",
    "BrowserTab",
    "get_active_tab",
    "get_active_window",
    "is_browser",
]

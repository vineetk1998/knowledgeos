"""Get active browser tab URL and title via AppleScript."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

log = logging.getLogger(__name__)

BROWSER_BUNDLE_IDS = {
    "com.google.Chrome",
}

CHROME_SCRIPT = """\
tell application "Google Chrome"
    set tabUrl to URL of active tab of front window
    set tabTitle to title of active tab of front window
    return tabUrl & linefeed & tabTitle
end tell
"""


@dataclass
class BrowserTab:
    url: str
    title: str
    browser: str = "chrome"


def is_browser(bundle_id: str) -> bool:
    return bundle_id in BROWSER_BUNDLE_IDS


def _get_chrome_tab() -> BrowserTab | None:
    try:
        result = subprocess.run(
            ["osascript", "-e", CHROME_SCRIPT],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0:
            log.debug("Chrome AppleScript failed: %s", result.stderr.strip())
            return None

        lines = result.stdout.strip().split("\n", 1)
        if len(lines) < 2:
            return None

        url, title = lines[0].strip(), lines[1].strip()
        if not url:
            return None

        return BrowserTab(url=url, title=title, browser="chrome")
    except subprocess.TimeoutExpired:
        log.debug("Chrome AppleScript timed out")
        return None
    except Exception:
        log.warning("Failed to get Chrome tab", exc_info=True)
        return None


def get_active_tab(bundle_id: str) -> BrowserTab | None:
    """Get the active tab for a known browser. Returns None for unknown browsers."""
    if bundle_id == "com.google.Chrome":
        return _get_chrome_tab()
    return None

"""Screenshot capture using mss. Saves PNG screenshots to disk."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

SCREENSHOT_BASE = Path.home() / ".knowledge-os" / "data" / "screenshots"


@dataclass
class ScreenshotResult:
    """Result of a successful screenshot capture."""

    file_path: str  # relative path from SCREENSHOT_BASE
    abs_path: str  # absolute path on disk
    width: int
    height: int
    file_size: int  # bytes


def capture_screenshot(
    segment_id: int, config: dict, *, ocr_fallback: bool = False
) -> ScreenshotResult | None:
    """Capture a screenshot of the primary monitor and save it as PNG.

    Parameters
    ----------
    segment_id:
        The activity segment ID (used in the filename).
    config:
        The full application config dict.
    ocr_fallback:
        If True, bypass the ``screenshots.enabled`` check (used when
        the OCR extractor triggers a capture even though standalone
        screenshots are disabled).

    Returns None on any failure instead of raising.
    """
    try:
        screenshots_cfg = config.get("screenshots", {})
        if not ocr_fallback and not screenshots_cfg.get("enabled", False):
            log.debug("Screenshots disabled in config and not an OCR fallback call")
            return None

        import mss
        import mss.tools

        with mss.mss() as sct:
            monitor = sct.monitors[1]  # primary display
            img = sct.grab(monitor)

        # Build destination path: YYYY/MM/DD/seg_{id}_{timestamp}.png
        now = datetime.now(timezone.utc)
        date_dir = now.strftime("%Y/%m/%d")
        timestamp = now.strftime("%H%M%S")
        filename = f"seg_{segment_id}_{timestamp}.png"
        rel_path = f"{date_dir}/{filename}"

        abs_dir = SCREENSHOT_BASE / date_dir
        abs_dir.mkdir(parents=True, exist_ok=True)
        abs_path = abs_dir / filename

        # Save as PNG using mss built-in tool (no Pillow needed)
        mss.tools.to_png(img.rgb, img.size, output=str(abs_path))

        file_size = abs_path.stat().st_size
        width, height = img.size

        log.info(
            "Screenshot saved: %s (%dx%d, %d bytes)",
            rel_path,
            width,
            height,
            file_size,
        )
        return ScreenshotResult(
            file_path=rel_path,
            abs_path=str(abs_path),
            width=width,
            height=height,
            file_size=file_size,
        )
    except Exception:
        log.warning("Screenshot capture failed", exc_info=True)
        return None

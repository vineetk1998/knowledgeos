"""Screenshot file management and cleanup."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from knowledgeos.storage.database import Database

log = logging.getLogger(__name__)

SCREENSHOT_BASE = Path.home() / ".knowledge-os" / "data" / "screenshots"


def cleanup_old_screenshots(db: Database, config: dict) -> int:
    """Delete screenshot files older than retention_days. Returns count deleted."""
    retention_days = config.get("screenshots", {}).get("retention_days", 30)
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    cutoff_str = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")

    screenshots = db.get_old_screenshots(cutoff_str)
    deleted = 0
    for sc in screenshots:
        file_path = sc.get("file_path")
        if not file_path:
            continue
        abs_path = SCREENSHOT_BASE / file_path
        try:
            if abs_path.exists():
                abs_path.unlink()
                deleted += 1
        except Exception:
            log.warning("Failed to delete screenshot: %s", file_path, exc_info=True)

    if deleted:
        log.info("Screenshot cleanup: deleted %d files", deleted)
    return deleted

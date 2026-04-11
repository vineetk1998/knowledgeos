"""OCR extractor -- fallback for segments with no better extraction method."""

from __future__ import annotations

import logging

from knowledgeos.capture.screenshot import capture_screenshot
from knowledgeos.extraction.base import BaseExtractor, ExtractionResult

log = logging.getLogger(__name__)


class OcrExtractor(BaseExtractor):
    """Capture a screenshot and run macOS-native OCR via ``ocrmac``.

    This extractor is meant to be registered **last** in the pipeline
    (lowest priority).  It fires for non-idle, non-excluded segments that
    have no URL or whose URL points to a domain where article extraction
    would not be useful (e.g. ``localhost``, dynamic web apps).
    """

    # Domains where article / transcript extraction is unlikely to help.
    _SKIP_URL_DOMAINS: frozenset[str] = frozenset({
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
    })

    def __init__(self, config: dict) -> None:
        self._config = config

    # ------------------------------------------------------------------
    # BaseExtractor interface
    # ------------------------------------------------------------------

    def can_handle(self, segment: dict) -> bool:
        """Return True when OCR is the best available extraction method."""
        try:
            if segment.get("is_idle") or segment.get("is_excluded"):
                return False

            screenshots_cfg = self._config.get("screenshots", {})
            if not screenshots_cfg.get("ocr_fallback_enabled", False):
                return False

            url = segment.get("url")
            if url:
                domain = segment.get("url_domain", "")
                # If the segment has a "real" URL that other extractors can
                # handle, defer to them.
                if domain and domain not in self._SKIP_URL_DOMAINS:
                    return False

            return True
        except Exception:
            log.warning("OcrExtractor.can_handle failed", exc_info=True)
            return False

    def extract(self, segment: dict) -> ExtractionResult:
        """Take a screenshot, OCR it, and return the text."""
        try:
            segment_id: int = segment.get("id", 0)

            # 1. Capture screenshot (bypass the "enabled" gate via ocr_fallback)
            result = capture_screenshot(
                segment_id, self._config, ocr_fallback=True
            )
            if result is None:
                return ExtractionResult(
                    content_type="ocr",
                    title=segment.get("window_title"),
                    body=None,
                    metadata={},
                    success=False,
                )

            # 2. Run OCR
            from ocrmac import ocrmac as _ocrmac

            annotations = _ocrmac.OCR(result.abs_path).recognize()
            # annotations: list of (text, confidence, bbox)
            texts: list[str] = []
            confidences: list[float] = []
            for entry in annotations:
                text = entry[0] if len(entry) > 0 else ""
                conf = float(entry[1]) if len(entry) > 1 else 0.0
                if text:
                    texts.append(text)
                    confidences.append(conf)

            body = "\n".join(texts) if texts else None
            avg_conf = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )

            log.info(
                "OCR extracted %d chars (avg confidence %.2f) for segment #%d",
                len(body) if body else 0,
                avg_conf,
                segment_id,
            )

            return ExtractionResult(
                content_type="ocr",
                title=segment.get("window_title"),
                body=body,
                metadata={
                    "screenshot_path": result.file_path,
                    "screenshot_abs_path": result.abs_path,
                    "screenshot_width": result.width,
                    "screenshot_height": result.height,
                    "screenshot_file_size": result.file_size,
                    "confidence_avg": round(avg_conf, 4),
                },
                success=bool(body),
            )
        except Exception:
            log.warning("OCR extraction failed for segment", exc_info=True)
            return ExtractionResult(
                content_type="ocr",
                title=segment.get("window_title"),
                body=None,
                metadata={},
                success=False,
            )

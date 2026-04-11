"""Article text extractor using trafilatura."""

from __future__ import annotations

import logging
from urllib.parse import urlparse

from knowledgeos.config import get_config
from knowledgeos.extraction.base import BaseExtractor, ExtractionResult

log = logging.getLogger(__name__)

# Domains where article extraction doesn't make sense — these have dynamic
# content that trafilatura can't extract well.  They'll be handled by other
# extractors or metadata-only in the future.
SKIP_DOMAINS: frozenset[str] = frozenset(
    {
        "google.com",
        "github.com",
        "stackoverflow.com",
        "twitter.com",
        "x.com",
        "reddit.com",
        "slack.com",
        "notion.so",
        "figma.com",
        "localhost",
    }
)

# Default maximum content length (characters) for extracted article body.
_DEFAULT_MAX_CONTENT_LENGTH = 50_000


def _is_youtube_url(url: str) -> bool:
    """Return True if the URL points to YouTube."""
    try:
        hostname = urlparse(url).hostname or ""
        hostname = hostname.lower().replace("www.", "")
        return hostname in ("youtube.com", "youtu.be")
    except Exception:
        return False


def _domain_from_url(url: str) -> str | None:
    """Extract the registrable domain from a URL (e.g. 'en.wikipedia.org' -> 'wikipedia.org')."""
    try:
        hostname = urlparse(url).hostname
        if not hostname:
            return None
        # Strip leading www.
        hostname = hostname.lower().removeprefix("www.")
        return hostname
    except Exception:
        return None


def _domain_in_skip_list(domain: str | None) -> bool:
    """Return True if the domain (or its parent) is in the skip list."""
    if not domain:
        return False
    # Check exact match and parent domain (e.g. "docs.google.com" matches "google.com")
    for skip in SKIP_DOMAINS:
        if domain == skip or domain.endswith("." + skip):
            return True
    return False


class ArticleExtractor(BaseExtractor):
    """Extracts article text from web pages using trafilatura."""

    def can_handle(self, segment: dict) -> bool:
        """Return True if the segment has a non-YouTube URL on a non-skipped domain."""
        url = segment.get("url")
        if not url:
            return False
        if _is_youtube_url(url):
            return False
        domain = _domain_from_url(url)
        if _domain_in_skip_list(domain):
            return False
        return True

    def extract(self, segment: dict) -> ExtractionResult:
        """Fetch the web page and extract its article text."""
        url = segment.get("url", "")
        domain = _domain_from_url(url)

        try:
            import trafilatura

            downloaded = trafilatura.fetch_url(url)
            if downloaded is None:
                log.warning("trafilatura.fetch_url returned None for %s", url)
                return ExtractionResult(
                    content_type="article",
                    title=segment.get("window_title"),
                    body=None,
                    metadata={"url": url, "domain": domain},
                    success=False,
                )

            text = trafilatura.extract(
                downloaded, include_comments=False, include_tables=True
            )

            if not text:
                log.warning("trafilatura.extract returned empty text for %s", url)
                return ExtractionResult(
                    content_type="article",
                    title=segment.get("window_title"),
                    body=None,
                    metadata={"url": url, "domain": domain},
                    success=False,
                )

            # Truncate to configured max length
            cfg = get_config()
            max_len = (
                cfg.get("extraction", {}).get(
                    "max_content_length", _DEFAULT_MAX_CONTENT_LENGTH
                )
            )
            if len(text) > max_len:
                text = text[:max_len]

            log.info("Extracted article from %s (%d chars)", url, len(text))
            return ExtractionResult(
                content_type="article",
                title=segment.get("window_title"),
                body=text,
                metadata={"url": url, "domain": domain, "length": len(text)},
                success=True,
            )

        except ImportError:
            log.error("trafilatura is not installed")
            return ExtractionResult(
                content_type="article",
                title=segment.get("window_title"),
                body=None,
                metadata={"url": url, "domain": domain},
                success=False,
            )

        except Exception as exc:
            log.warning("Article extraction failed for %s: %s", url, exc)
            return ExtractionResult(
                content_type="article",
                title=segment.get("window_title"),
                body=None,
                metadata={"url": url, "domain": domain, "error": str(exc)},
                success=False,
            )

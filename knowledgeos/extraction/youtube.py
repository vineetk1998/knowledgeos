"""YouTube transcript extractor."""

from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs, urlparse

from knowledgeos.extraction.base import BaseExtractor, ExtractionResult

log = logging.getLogger(__name__)

# Patterns that identify a YouTube watch URL
_YOUTUBE_WATCH_RE = re.compile(
    r"(?:https?://)?(?:www\.)?youtube\.com/watch", re.IGNORECASE
)
_YOUTU_BE_RE = re.compile(
    r"(?:https?://)?youtu\.be/([A-Za-z0-9_-]+)", re.IGNORECASE
)


def _parse_video_id(url: str) -> str | None:
    """Extract the video ID from a YouTube URL.

    Supports:
        - https://www.youtube.com/watch?v=VIDEO_ID
        - https://youtu.be/VIDEO_ID
    """
    parsed = urlparse(url)

    # youtube.com/watch?v=VIDEO_ID
    if parsed.hostname and parsed.hostname.replace("www.", "") == "youtube.com":
        qs = parse_qs(parsed.query)
        video_ids = qs.get("v")
        if video_ids:
            return video_ids[0]
        return None

    # youtu.be/VIDEO_ID
    if parsed.hostname == "youtu.be":
        # Path is /VIDEO_ID
        path = parsed.path.lstrip("/")
        if path:
            return path.split("/")[0]
        return None

    return None


def _is_youtube_url(url: str | None) -> bool:
    """Return True if the URL points to a YouTube video."""
    if not url:
        return False
    return bool(_YOUTUBE_WATCH_RE.search(url) or _YOUTU_BE_RE.search(url))


class YouTubeExtractor(BaseExtractor):
    """Extracts transcripts from YouTube videos using youtube-transcript-api."""

    def can_handle(self, segment: dict) -> bool:
        """Return True if the segment has a YouTube video URL."""
        return _is_youtube_url(segment.get("url"))

    def extract(self, segment: dict) -> ExtractionResult:
        """Fetch the YouTube transcript and return it as an ExtractionResult."""
        url = segment.get("url", "")
        video_id = _parse_video_id(url)

        if not video_id:
            log.warning("Could not parse video ID from URL: %s", url)
            return ExtractionResult(
                content_type="transcript",
                title=segment.get("window_title"),
                body=None,
                metadata={"url": url},
                success=False,
            )

        try:
            from youtube_transcript_api import YouTubeTranscriptApi

            transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
            full_text = " ".join(entry["text"] for entry in transcript_list)

            log.info(
                "Fetched transcript for video %s (%d segments)",
                video_id,
                len(transcript_list),
            )
            return ExtractionResult(
                content_type="transcript",
                title=segment.get("window_title"),
                body=full_text,
                metadata={
                    "video_id": video_id,
                    "url": url,
                    "transcript_segments": len(transcript_list),
                },
                success=True,
            )

        except ImportError:
            log.error("youtube-transcript-api is not installed")
            return ExtractionResult(
                content_type="transcript",
                title=segment.get("window_title"),
                body=None,
                metadata={"video_id": video_id, "url": url},
                success=False,
            )

        except Exception as exc:
            # Covers TranscriptsDisabled, NoTranscriptFound, network errors, etc.
            log.warning(
                "Failed to fetch transcript for video %s: %s", video_id, exc
            )
            return ExtractionResult(
                content_type="transcript",
                title=segment.get("window_title"),
                body=None,
                metadata={"video_id": video_id, "url": url, "error": str(exc)},
                success=False,
            )

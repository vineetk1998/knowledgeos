"""IDE context extractor -- parses VS Code / Cursor window titles."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath

from knowledgeos.extraction.base import BaseExtractor, ExtractionResult

log = logging.getLogger(__name__)

KNOWN_IDE_BUNDLES: dict[str, str] = {
    "com.microsoft.VSCode": "VS Code",
    "com.todesktop.230313mzl4w4u92": "Cursor",
}

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".java": "Java",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".c": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".h": "C",
    ".hpp": "C++",
    ".cs": "C#",
    ".php": "PHP",
    ".lua": "Lua",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".less": "Less",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".sql": "SQL",
    ".md": "Markdown",
    ".r": "R",
    ".scala": "Scala",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".zig": "Zig",
    ".vim": "Vim Script",
    ".el": "Emacs Lisp",
}


def _parse_window_title(title: str) -> tuple[str | None, str | None]:
    """Parse an IDE window title into (filename, project_name).

    VS Code format: ``filename.py -- project_name -- Visual Studio Code``
    Cursor format:  ``filename.py -- project_name -- Cursor``

    The separator is `` \u2014 `` (em-dash surrounded by spaces).
    Returns (None, None) if the title can't be parsed.
    """
    if not title:
        return None, None

    # Split on the em-dash separator used by VS Code / Cursor
    parts = [p.strip() for p in title.split("\u2014")]

    if len(parts) >= 3:
        # filename -- project -- IDE
        return parts[0], parts[1]
    if len(parts) == 2:
        # Could be "filename -- IDE" (no project)
        return parts[0], None
    return None, None


def _detect_language(filename: str) -> str | None:
    """Infer programming language from the file extension."""
    if not filename:
        return None
    suffix = PurePosixPath(filename).suffix.lower()
    return EXTENSION_LANGUAGES.get(suffix)


class IdeExtractor(BaseExtractor):
    """Extracts IDE context from VS Code / Cursor window titles."""

    def can_handle(self, segment: dict) -> bool:
        bundle_id = segment.get("app_bundle_id", "")
        return bundle_id in KNOWN_IDE_BUNDLES

    def extract(self, segment: dict) -> ExtractionResult:
        try:
            bundle_id = segment.get("app_bundle_id", "")
            ide_name = KNOWN_IDE_BUNDLES.get(bundle_id, "Unknown IDE")
            window_title = segment.get("window_title", "") or ""

            filename, project = _parse_window_title(window_title)
            language = _detect_language(filename) if filename else None

            metadata: dict = {"ide": ide_name}
            if filename:
                metadata["file_path"] = filename
            if project:
                metadata["project"] = project
            if language:
                metadata["language"] = language

            return ExtractionResult(
                content_type="ide_context",
                title=filename,
                body=None,
                metadata=metadata,
                success=True,
            )
        except Exception:
            log.error("IDE extraction failed for segment %s", segment.get("id"), exc_info=True)
            return ExtractionResult(
                content_type="ide_context",
                success=False,
            )

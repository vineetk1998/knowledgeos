"""Base extractor interface for the extraction pipeline."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ExtractionResult:
    """Result from an extractor."""

    content_type: str  # 'transcript', 'article', 'ocr', 'ide_context'
    title: str | None = None
    body: str | None = None
    metadata: dict = field(default_factory=dict)
    success: bool = True


class BaseExtractor(ABC):
    """Abstract base class for content extractors."""

    @abstractmethod
    def can_handle(self, segment: dict) -> bool:
        """Return True if this extractor can process this segment."""

    @abstractmethod
    def extract(self, segment: dict) -> ExtractionResult:
        """Extract content from the segment. Should not raise -- return success=False on failure."""

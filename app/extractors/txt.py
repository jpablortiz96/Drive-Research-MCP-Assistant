from pathlib import Path

from app.extractors.base import ExtractedDocument, TextExtractor


class TxtExtractor(TextExtractor):
    def extract(self, path: Path) -> ExtractedDocument:
        return ExtractedDocument(
            text=path.read_text(encoding="utf-8"),
            metadata={"filename": path.name, "extractor": "txt"},
        )


from pathlib import Path

from app.extractors.base import ExtractedDocument, TextExtractor


class GoogleDocsExtractor(TextExtractor):
    """Placeholder Google Docs extractor.

    TODO Step 1: export Google Docs through Drive API and normalize document text.
    """

    def extract(self, path: Path) -> ExtractedDocument:
        return ExtractedDocument(
            text=path.read_text(encoding="utf-8"),
            metadata={"filename": path.name, "extractor": "google_docs"},
        )

    def extract_exported_text(self, document_id: str, text: str) -> ExtractedDocument:
        return ExtractedDocument(
            text=text,
            metadata={"document_id": document_id, "extractor": "google_docs"},
        )

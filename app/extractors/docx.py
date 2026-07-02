from pathlib import Path

from docx import Document

from app.extractors.base import ExtractedDocument, TextExtractor


class DocxExtractor(TextExtractor):
    """Extract paragraphs and table cell text from DOCX documents."""

    def extract(self, path: Path) -> ExtractedDocument:
        document = Document(path)
        parts: list[str] = []

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                parts.append(text)

        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))

        title = document.core_properties.title or path.stem
        return ExtractedDocument(
            text="\n\n".join(parts),
            metadata={
                "filename": path.name,
                "title": title,
                "extractor": "docx",
                "source_type": "docx",
            },
        )

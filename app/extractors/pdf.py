from pathlib import Path

import fitz
from PIL import Image

from app.extractors.base import ExtractedDocument, ExtractedTextUnit, TextExtractor


class PdfExtractor(TextExtractor):
    """Extract text from PDFs page by page.

    If a PDF contains no extractable text, the extractor returns a clean
    `scanned_pdf_pending_ocr` status so the indexer can report it without crashing.
    """

    def extract(self, path: Path) -> ExtractedDocument:
        units: list[ExtractedTextUnit] = []
        with fitz.open(path) as document:
            for page_index, page in enumerate(document, start=1):
                text = page.get_text("text").strip()
                if not text:
                    continue
                units.append(
                    ExtractedTextUnit(
                        text=text,
                        metadata={
                            "filename": path.name,
                            "extractor": "pdf",
                            "page_number": page_index,
                            "source_type": "pdf",
                        },
                        page_number=page_index,
                        source_type="pdf",
                    )
                )

        if not units:
            ocr_units = _ocr_pages(path)
            if ocr_units:
                return ExtractedDocument(
                    text="\n\n".join(unit.text for unit in ocr_units),
                    metadata={"filename": path.name, "extractor": "pdf_ocr"},
                    units=ocr_units,
                )
            return ExtractedDocument(
                text="",
                metadata={"filename": path.name, "extractor": "pdf"},
                status="scanned_pdf_pending_ocr",
            )

        return ExtractedDocument(
            text="\n\n".join(unit.text for unit in units),
            metadata={"filename": path.name, "extractor": "pdf"},
            units=units,
        )


def _ocr_pages(path: Path) -> list[ExtractedTextUnit]:
    try:
        import pytesseract
    except ImportError:
        return []

    units: list[ExtractedTextUnit] = []
    try:
        with fitz.open(path) as document:
            for page_index, page in enumerate(document, start=1):
                pixmap = page.get_pixmap(dpi=200)
                image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                text = pytesseract.image_to_string(image).strip()
                if not text:
                    continue
                units.append(
                    ExtractedTextUnit(
                        text=text,
                        metadata={
                            "filename": path.name,
                            "extractor": "pdf_ocr",
                            "page_number": page_index,
                            "source_type": "scanned_pdf_ocr",
                        },
                        page_number=page_index,
                        source_type="scanned_pdf_ocr",
                    )
                )
    except Exception:
        return []
    return units

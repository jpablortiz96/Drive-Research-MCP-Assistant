import sys
from pathlib import Path
from types import SimpleNamespace

import fitz
from docx import Document
from PIL import Image

from app.extractors.docx import DocxExtractor
from app.extractors.image_ocr import ImageOcrExtractor
from app.extractors.pdf import PdfExtractor


def create_text_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Jane Doe says the event happened on March 14.")
    document.save(path)
    document.close()


def test_pdf_extractor_preserves_page_numbers(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    create_text_pdf(pdf_path)

    extracted = PdfExtractor().extract(pdf_path)

    assert extracted.status == "extracted"
    assert extracted.units
    assert extracted.units[0].page_number == 1
    assert "March 14" in extracted.units[0].text


def test_docx_extractor_extracts_paragraphs_and_tables(tmp_path: Path) -> None:
    docx_path = tmp_path / "sample.docx"
    document = Document()
    document.core_properties.title = "Research Memo"
    document.add_paragraph("This is a research document paragraph.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Witness"
    table.cell(0, 1).text = "March 15"
    document.save(docx_path)

    extracted = DocxExtractor().extract(docx_path)

    assert "research document paragraph" in extracted.text
    assert "Witness | March 15" in extracted.text
    assert extracted.metadata["title"] == "Research Memo"


def test_image_ocr_uses_mocked_pytesseract(monkeypatch, tmp_path: Path) -> None:
    image_path = tmp_path / "scan.png"
    Image.new("RGB", (100, 40), color="white").save(image_path)
    fake_tesseract = SimpleNamespace(
        image_to_string=lambda image: "Municipal OCR record says March 15."
    )
    monkeypatch.setitem(sys.modules, "pytesseract", fake_tesseract)

    extracted = ImageOcrExtractor().extract(image_path)

    assert extracted.status == "extracted"
    assert "Municipal OCR record" in extracted.text


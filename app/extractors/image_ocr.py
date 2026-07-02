import base64
from pathlib import Path

from openai import OpenAI
from PIL import Image

from app.config import Settings, get_settings
from app.extractors.base import ExtractedDocument, TextExtractor


class ImageOcrExtractor(TextExtractor):
    """Extract text from images with optional Tesseract or OpenAI vision OCR."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def extract(self, path: Path) -> ExtractedDocument:
        Image.open(path).verify()

        if self.settings.ocr_vision_mode.lower() == "openai" and self.settings.openai_api_key:
            return self._extract_with_openai(path)

        try:
            import pytesseract
        except ImportError:
            return _pending(path, "pytesseract is not installed.")

        try:
            text = pytesseract.image_to_string(Image.open(path)).strip()
        except Exception as exc:
            return _pending(path, f"Tesseract OCR is unavailable: {exc}")

        if not text:
            return _pending(path, "OCR completed but no text was detected.")

        return ExtractedDocument(
            text=text,
            metadata={
                "filename": path.name,
                "extractor": "image_ocr",
                "source_type": "image_ocr",
            },
        )

    def _extract_with_openai(self, path: Path) -> ExtractedDocument:
        client = OpenAI(api_key=self.settings.openai_api_key)
        try:
            encoded_image = base64.b64encode(path.read_bytes()).decode("ascii")
            media_type = (
                "jpeg"
                if path.suffix.lower() in {".jpg", ".jpeg"}
                else path.suffix.lstrip(".")
            )
            response = client.responses.create(
                model=self.settings.openai_answer_model,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_text",
                                "text": "Extract all readable text from this image.",
                            },
                            {
                                "type": "input_image",
                                "image_url": f"data:image/{media_type};base64,{encoded_image}",
                            },
                        ],
                    }
                ],
            )
        except Exception as exc:
            return _pending(path, f"OpenAI vision OCR failed: {exc}")

        text = getattr(response, "output_text", "").strip()
        if not text:
            return _pending(path, "OpenAI vision OCR returned no text.")
        return ExtractedDocument(
            text=text,
            metadata={
                "filename": path.name,
                "extractor": "openai_vision_ocr",
                "source_type": "image_ocr",
            },
        )


def _pending(path: Path, reason: str) -> ExtractedDocument:
    return ExtractedDocument(
        text="",
        metadata={
            "filename": path.name,
            "extractor": "image_ocr",
            "pending_reason": reason,
            "source_type": "image_ocr",
        },
        status="pending_ocr",
    )

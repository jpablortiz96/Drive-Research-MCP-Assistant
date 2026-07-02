from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ExtractedTextUnit:
    text: str
    metadata: dict[str, str | int | bool | None] = field(default_factory=dict)
    page_number: int | None = None
    source_type: str | None = None
    status: str = "extracted"


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    metadata: dict[str, str | int | bool | None]
    units: list[ExtractedTextUnit] = field(default_factory=list)
    status: str = "extracted"

    def text_units(self) -> list[ExtractedTextUnit]:
        if self.units:
            return self.units
        return [
            ExtractedTextUnit(
                text=self.text,
                metadata=self.metadata,
                page_number=_optional_int(self.metadata.get("page_number")),
                source_type=_optional_str(self.metadata.get("source_type")),
                status=self.status,
            )
        ]


class TextExtractor(ABC):
    @abstractmethod
    def extract(self, path: Path) -> ExtractedDocument:
        ...


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return int(value)


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)

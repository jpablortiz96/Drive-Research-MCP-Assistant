from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str
    start_char: int
    end_char: int


def chunk_text(text: str, *, chunk_size: int = 900, overlap: int = 150) -> list[TextChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if overlap < 0:
        raise ValueError("overlap must be zero or greater")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    normalized = " ".join(text.split())
    if not normalized:
        return []

    chunks: list[TextChunk] = []
    start = 0
    text_length = len(normalized)

    while start < text_length:
        hard_end = min(start + chunk_size, text_length)
        end = _find_natural_break(normalized, start, hard_end)
        chunk = normalized[start:end].strip()

        if chunk:
            leading_trim = len(normalized[start:end]) - len(normalized[start:end].lstrip())
            trailing_trim = len(normalized[start:end]) - len(normalized[start:end].rstrip())
            chunks.append(
                TextChunk(
                    index=len(chunks),
                    text=chunk,
                    start_char=start + leading_trim,
                    end_char=end - trailing_trim,
                )
            )

        if end >= text_length:
            break

        next_start = max(end - overlap, start + 1)
        while next_start < text_length and normalized[next_start].isspace():
            next_start += 1
        start = next_start

    return chunks


def _find_natural_break(text: str, start: int, hard_end: int) -> int:
    if hard_end >= len(text):
        return hard_end

    window = text[start:hard_end]
    for separator in (". ", "? ", "! ", "; ", ": ", ", ", " "):
        position = window.rfind(separator)
        if position >= max(0, len(window) // 2):
            return start + position + len(separator.rstrip())
    return hard_end


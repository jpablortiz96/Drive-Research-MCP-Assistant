import pytest

from app.indexing.chunker import chunk_text


def test_chunk_text_returns_overlapping_chunks() -> None:
    text = " ".join(f"word{i}" for i in range(80))

    chunks = chunk_text(text, chunk_size=90, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 90 for chunk in chunks)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert chunks[1].start_char < chunks[0].end_char


def test_chunk_text_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError, match="overlap"):
        chunk_text("hello world", chunk_size=100, overlap=100)


def test_chunk_text_ignores_empty_input() -> None:
    assert chunk_text(" \n\t ") == []


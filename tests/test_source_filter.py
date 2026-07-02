from app.rag.source_filter import filter_chunks, should_exclude_source
from app.schemas import SearchHit


def make_hit(title: str, source_type: str = "text_file", score: float = 0.9) -> SearchHit:
    return SearchHit(
        chunk_id=f"{title}:0",
        text=f"Research text from {title}.",
        score=score,
        citation=f"{title}#chunk-0",
        source_id=1,
        source_title=title,
        chunk_index=0,
        metadata={
            "source_id": 1,
            "source_title": title,
            "source_type": source_type,
            "chunk_id": f"{title}:0",
            "chunk_index": 0,
        },
    )


def test_should_exclude_helper_sources() -> None:
    patterns = ["README*", "*_QUERIES*", "*.md", "DEMO_SCRIPT*", "ARCHITECTURE*"]

    assert should_exclude_source("README_TEST_QUERIES.txt", "text_file", patterns)
    assert should_exclude_source("ARCHITECTURE.md", "text_file", patterns)
    assert not should_exclude_source("Interview Jane Doe.txt", "text_file", patterns)
    assert not should_exclude_source("Research Source", "google_doc", patterns)


def test_filter_chunks_excludes_queries_and_caps_per_source() -> None:
    chunks = [
        make_hit("README_TEST_QUERIES.txt", score=0.99),
        make_hit("Interview Jane Doe.txt", score=0.95),
        make_hit("Interview Jane Doe.txt", score=0.90),
        make_hit("Interview Jane Doe.txt", score=0.80),
        make_hit("News Article.txt", score=0.70),
    ]

    filtered = filter_chunks(chunks, max_per_source=2)

    assert [chunk.source_title for chunk in filtered] == [
        "Interview Jane Doe.txt",
        "Interview Jane Doe.txt",
        "News Article.txt",
    ]


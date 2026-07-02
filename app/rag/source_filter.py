from fnmatch import fnmatch

from app.schemas import SearchHit

DEFAULT_EXCLUDED_SOURCE_PATTERNS = [
    "README*",
    "*_QUERIES*",
    "*.md",
    "DEMO_SCRIPT*",
    "ARCHITECTURE*",
]


def should_exclude_source(title: str, source_type: str, patterns: list[str]) -> bool:
    """Return True for helper/demo files that should not drive research answers."""
    normalized_title = title.strip()
    normalized_type = source_type.strip().lower()

    if normalized_type in {"pdf", "google_doc", "pdf_book_excerpt"} and not _helper_title(
        normalized_title
    ):
        return False

    return any(fnmatch(normalized_title, pattern) for pattern in patterns)


def filter_chunks(
    chunks: list[SearchHit],
    patterns: list[str] | None = None,
    max_per_source: int = 2,
) -> list[SearchHit]:
    active_patterns = patterns or DEFAULT_EXCLUDED_SOURCE_PATTERNS
    kept: list[SearchHit] = []
    counts_by_source: dict[str, int] = {}

    for chunk in chunks:
        source_type = str(chunk.metadata.get("source_type", ""))
        if should_exclude_source(chunk.source_title, source_type, active_patterns):
            continue

        count = counts_by_source.get(chunk.source_title, 0)
        if count >= max_per_source:
            continue

        kept.append(chunk)
        counts_by_source[chunk.source_title] = count + 1

    return kept


def _helper_title(title: str) -> bool:
    upper_title = title.upper()
    return any(
        marker in upper_title
        for marker in ("README", "_QUERIES", "DEMO_SCRIPT", "ARCHITECTURE")
    )


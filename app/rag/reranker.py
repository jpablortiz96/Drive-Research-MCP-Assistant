from app.schemas import SearchHit


def diversify_chunks(chunks: list[SearchHit], *, max_per_source: int = 2) -> list[SearchHit]:
    """Sort by score and keep source diversity with a small per-source cap."""
    sorted_chunks = sorted(chunks, key=lambda chunk: chunk.score, reverse=True)
    counts_by_source: dict[str, int] = {}
    diversified: list[SearchHit] = []

    for chunk in sorted_chunks:
        count = counts_by_source.get(chunk.source_title, 0)
        if count >= max_per_source:
            continue
        diversified.append(chunk)
        counts_by_source[chunk.source_title] = count + 1

    return diversified


def format_citation(metadata: dict[str, str | int | float | bool | None]) -> str:
    source_title = metadata.get("source_title", "Unknown source")
    chunk_index = metadata.get("chunk_index", "?")
    return f"{source_title}#chunk-{chunk_index}"


def citation_object(
    *,
    text: str,
    metadata: dict[str, str | int | float | bool | None],
) -> dict[str, str | int | None]:
    return {
        "title": str(metadata.get("source_title", "Unknown source")),
        "source_type": str(metadata.get("source_type", "unknown")),
        "drive_url": _optional_str(metadata.get("drive_url")),
        "page_number": _optional_int(metadata.get("page_number")),
        "excerpt": _excerpt(text),
    }


def _excerpt(text: str, max_length: int = 220) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_length:
        return compact
    return compact[: max_length - 3].rstrip() + "..."


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return int(value)

import sqlite3
from datetime import datetime

from app import db
from app.models import Source, SourceStatus


def _source_from_row(row: sqlite3.Row) -> Source:
    return Source(
        id=row["id"],
        project_id=row["project_id"],
        title=row["title"],
        source_type=row["source_type"],
        mime_type=row["mime_type"],
        origin_url=row["origin_url"],
        drive_url=row["drive_url"] or row["origin_url"],
        page_number=row["page_number"],
        drive_file_id=row["drive_file_id"],
        drive_modified_time=row["drive_modified_time"],
        embedding_provider=row["embedding_provider"],
        embedding_model=row["embedding_model"],
        embedding_dimension=row["embedding_dimension"],
        embedding_profile_id=row["embedding_profile_id"],
        extractor_version=row["extractor_version"],
        checksum=row["checksum"],
        status=SourceStatus(row["status"]),
        error_message=row["error_message"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def create_source(
    connection: sqlite3.Connection,
    *,
    project_id: int,
    title: str,
    source_type: str,
    mime_type: str | None = None,
    origin_url: str | None = None,
    drive_url: str | None = None,
    page_number: int | None = None,
    drive_file_id: str | None = None,
    drive_modified_time: str | None = None,
    embedding_provider: str | None = None,
    embedding_model: str | None = None,
    embedding_dimension: int | None = None,
    embedding_profile_id: str | None = None,
    extractor_version: str | None = None,
    checksum: str | None = None,
    status: SourceStatus = SourceStatus.PENDING,
) -> Source:
    now = db.utc_now()
    cursor = connection.execute(
        """
        INSERT INTO sources (
            project_id, title, source_type, mime_type, origin_url, drive_url, page_number,
            drive_file_id, drive_modified_time, embedding_provider, embedding_model,
            embedding_dimension, embedding_profile_id, extractor_version, checksum,
            status, error_message, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
        """,
        (
            project_id,
            title,
            source_type,
            mime_type,
            origin_url,
            drive_url or origin_url,
            page_number,
            drive_file_id,
            drive_modified_time,
            embedding_provider,
            embedding_model,
            embedding_dimension,
            embedding_profile_id,
            extractor_version,
            checksum,
            status.value,
            now,
            now,
        ),
    )
    row = connection.execute("SELECT * FROM sources WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _source_from_row(row)


def list_sources_for_project(connection: sqlite3.Connection, project_id: int) -> list[Source]:
    rows = connection.execute(
        "SELECT * FROM sources WHERE project_id = ? ORDER BY created_at ASC",
        (project_id,),
    ).fetchall()
    return [_source_from_row(row) for row in rows]


def delete_sources(connection: sqlite3.Connection, source_ids: list[int]) -> None:
    if not source_ids:
        return
    placeholders = ",".join("?" for _ in source_ids)
    connection.execute(f"DELETE FROM sources WHERE id IN ({placeholders})", source_ids)


def get_source(connection: sqlite3.Connection, source_id: int) -> Source | None:
    row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return _source_from_row(row) if row else None


def mark_source_indexed(connection: sqlite3.Connection, source_id: int) -> None:
    connection.execute(
        """
        UPDATE sources
        SET status = ?, error_message = NULL, updated_at = ?
        WHERE id = ?
        """,
        (SourceStatus.INDEXED.value, db.utc_now(), source_id),
    )


def mark_source_failed(connection: sqlite3.Connection, source_id: int, message: str) -> None:
    connection.execute(
        """
        UPDATE sources
        SET status = ?, error_message = ?, updated_at = ?
        WHERE id = ?
        """,
        (SourceStatus.FAILED.value, message, db.utc_now(), source_id),
    )

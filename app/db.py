import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.config import Settings, get_settings


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def connect(database_path: Path | None = None) -> sqlite3.Connection:
    settings = get_settings()
    path = database_path or settings.database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def connection_scope(settings: Settings | None = None) -> Iterator[sqlite3.Connection]:
    active_settings = settings or get_settings()
    connection = connect(active_settings.database_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(settings: Settings | None = None) -> None:
    active_settings = settings or get_settings()
    active_settings.ensure_local_directories()
    with connection_scope(active_settings) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE,
                drive_folder_id TEXT,
                description TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                mime_type TEXT,
                origin_url TEXT,
                drive_url TEXT,
                page_number INTEGER,
                drive_file_id TEXT,
                drive_modified_time TEXT,
                embedding_provider TEXT,
                embedding_model TEXT,
                embedding_dimension INTEGER,
                embedding_profile_id TEXT,
                extractor_version TEXT,
                checksum TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sources_project_id ON sources(project_id);
            CREATE INDEX IF NOT EXISTS idx_sources_checksum ON sources(checksum);
            """
        )
        _ensure_column(connection, "sources", "drive_url", "TEXT")
        _ensure_column(connection, "sources", "page_number", "INTEGER")
        _ensure_column(connection, "sources", "drive_file_id", "TEXT")
        _ensure_column(connection, "sources", "drive_modified_time", "TEXT")
        _ensure_column(connection, "sources", "embedding_provider", "TEXT")
        _ensure_column(connection, "sources", "embedding_model", "TEXT")
        _ensure_column(connection, "sources", "embedding_dimension", "INTEGER")
        _ensure_column(connection, "sources", "embedding_profile_id", "TEXT")
        _ensure_column(connection, "sources", "extractor_version", "TEXT")


def _ensure_column(
    connection: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_type: str,
) -> None:
    columns = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    if column_name not in {column["name"] for column in columns}:
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")

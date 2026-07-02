from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class SourceStatus(StrEnum):
    PENDING = "pending"
    INDEXED = "indexed"
    FAILED = "failed"


@dataclass(frozen=True)
class Project:
    id: int
    name: str
    slug: str
    drive_folder_id: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Source:
    id: int
    project_id: int
    title: str
    source_type: str
    mime_type: str | None
    origin_url: str | None
    drive_url: str | None
    page_number: int | None
    drive_file_id: str | None
    drive_modified_time: str | None
    embedding_provider: str | None
    embedding_model: str | None
    embedding_dimension: int | None
    embedding_profile_id: str | None
    extractor_version: str | None
    checksum: str | None
    status: SourceStatus
    error_message: str | None
    created_at: datetime
    updated_at: datetime

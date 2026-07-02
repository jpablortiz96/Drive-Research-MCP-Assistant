from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1)
    description: str | None = None
    drive_folder_id: str | None = None
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]*$")


class ProjectRead(BaseModel):
    id: int
    name: str
    slug: str
    drive_folder_id: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


class SourceRead(BaseModel):
    id: int
    project_id: int
    title: str
    source_type: str
    mime_type: str | None
    origin_url: str | None
    drive_url: str | None
    page_number: int | None
    drive_file_id: str | None = None
    drive_modified_time: str | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    embedding_dimension: int | None = None
    embedding_profile_id: str | None = None
    extractor_version: str | None = None
    checksum: str | None
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    project_slug: str | None = None
    limit: int | None = Field(default=None, ge=1, le=20)


class SearchHit(BaseModel):
    chunk_id: str
    text: str
    score: float
    citation: str
    source_id: int
    source_title: str
    chunk_index: int
    metadata: dict[str, str | int | float | bool | None]


class Citation(BaseModel):
    title: str
    source_type: str
    drive_url: str | None
    page_number: int | None = None
    excerpt: str


class RetrievalResponse(BaseModel):
    project_id: int
    query: str
    answer_context: str
    matching_chunks: list[SearchHit]
    citations: list[Citation]


class SearchResponse(BaseModel):
    project_slug: str | None = None
    project_id: int | None = None
    query: str
    results: list[SearchHit]


class HealthResponse(BaseModel):
    status: str
    embedding_provider: str
    sample_data_enabled: bool


class DriveAuthStatus(BaseModel):
    credentials_file_found: bool
    token_file_found: bool
    authenticated: bool
    scopes: list[str]


class DriveIndexRequest(BaseModel):
    drive_folder_id: str | None = None
    recursive: bool = True
    force_reindex: bool = False


class ProjectReindexRequest(BaseModel):
    recursive: bool = True
    force: bool = True


class IndexStatusResponse(BaseModel):
    project_id: int
    sources_count: int
    chunks_count: int | None
    current_embedding_profile: str
    indexed_embedding_profiles: list[str]
    needs_reindex: bool
    source_breakdown: list[dict[str, str | int | bool | None]]
    last_indexed_at: datetime | None


AnswerStyle = Literal[
    "research_brief",
    "facts",
    "conflicts",
    "quotes",
    "timeline",
    "source_strength",
]


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=30)
    answer_style: AnswerStyle = "research_brief"


class KeyFinding(BaseModel):
    claim: str
    citations: list[str]


class ConflictItem(BaseModel):
    issue: str
    account_a: str
    account_b: str
    likely_resolution: str
    citations: list[str]


class DocumentaryQuote(BaseModel):
    quote: str
    speaker_or_source: str
    citation: str


class RetrievalDebug(BaseModel):
    chunks_used: int
    sources_used: int
    answer_engine: str


class AskResponse(BaseModel):
    project_id: int
    question: str
    answer_style: AnswerStyle
    answer: str
    key_findings: list[KeyFinding]
    conflicts: list[ConflictItem]
    documentary_quotes: list[DocumentaryQuote]
    citations: list[Citation]
    source_links: list[str]
    retrieval_debug: RetrievalDebug

from datetime import datetime

from app import db
from app.config import Settings, get_settings
from app.rag.embeddings import get_embedding_provider
from app.rag.vector_store import ChromaVectorStore
from app.sources import list_sources_for_project

UNKNOWN_PROFILE = "unknown"


class EmbeddingProfileMismatchError(RuntimeError):
    def __init__(
        self,
        *,
        project_id: int,
        current_embedding_profile: str,
        indexed_embedding_profile: str,
    ) -> None:
        self.project_id = project_id
        self.current_embedding_profile = current_embedding_profile
        self.indexed_embedding_profile = indexed_embedding_profile
        super().__init__(
            "This project was indexed with a different embedding profile. "
            "Please reindex the project."
        )

    def to_error_response(self) -> dict[str, object]:
        return {
            "error": True,
            "code": "EMBEDDING_PROFILE_MISMATCH",
            "message": str(self),
            "current_embedding_profile": self.current_embedding_profile,
            "indexed_embedding_profile": self.indexed_embedding_profile,
            "suggested_action": (
                f"Run POST /projects/{self.project_id}/drive-index with "
                "force_reindex=true"
            ),
        }


def get_project_index_status(
    *,
    project_id: int,
    settings: Settings | None = None,
) -> dict[str, object]:
    active_settings = settings or get_settings()
    current_profile = get_embedding_provider(active_settings).profile_id
    with db.connection_scope(active_settings) as connection:
        sources = list_sources_for_project(connection, project_id)

    indexed_profiles = sorted(
        {source.embedding_profile_id or UNKNOWN_PROFILE for source in sources}
    )
    needs_reindex = bool(
        sources
        and (
            UNKNOWN_PROFILE in indexed_profiles
            or any(profile != current_profile for profile in indexed_profiles)
        )
    )
    updated_times = [source.updated_at for source in sources if source.updated_at is not None]
    last_indexed_at: datetime | None = max(updated_times) if updated_times else None

    return {
        "project_id": project_id,
        "sources_count": len(sources),
        "chunks_count": ChromaVectorStore(active_settings).count_by_project(project_id=project_id),
        "current_embedding_profile": current_profile,
        "indexed_embedding_profiles": indexed_profiles,
        "needs_reindex": needs_reindex,
        "source_breakdown": [
            {
                "source_id": source.id,
                "title": source.title,
                "source_type": source.source_type,
                "drive_file_id": source.drive_file_id,
                "drive_modified_time": source.drive_modified_time,
                "embedding_profile_id": source.embedding_profile_id or UNKNOWN_PROFILE,
                "extractor_version": source.extractor_version,
                "status": source.status.value,
                "needs_reindex": (source.embedding_profile_id or UNKNOWN_PROFILE)
                != current_profile,
            }
            for source in sources
        ],
        "last_indexed_at": last_indexed_at,
    }


def raise_if_embedding_profile_mismatch(
    *,
    project_id: int,
    settings: Settings | None = None,
) -> None:
    status = get_project_index_status(project_id=project_id, settings=settings)
    if not status["needs_reindex"]:
        return
    indexed_profiles = status["indexed_embedding_profiles"]
    indexed_profile = ", ".join(indexed_profiles) if indexed_profiles else UNKNOWN_PROFILE
    raise EmbeddingProfileMismatchError(
        project_id=project_id,
        current_embedding_profile=str(status["current_embedding_profile"]),
        indexed_embedding_profile=indexed_profile,
    )

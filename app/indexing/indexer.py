from hashlib import sha256

from app import db
from app.config import Settings, get_settings
from app.indexing.chunker import chunk_text
from app.models import SourceStatus
from app.projects import get_project_by_id, get_project_by_slug
from app.rag.embeddings import EmbeddingProvider, get_embedding_provider
from app.rag.vector_store import ChromaVectorStore, VectorStore
from app.sources import create_source, mark_source_failed, mark_source_indexed


class Indexer:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        embeddings: EmbeddingProvider | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embeddings = embeddings or get_embedding_provider(self.settings)
        self.vector_store = vector_store or ChromaVectorStore(self.settings)

    def index_text_source(
        self,
        *,
        project_slug: str,
        title: str,
        text: str,
        source_type: str = "sample",
        mime_type: str | None = "text/plain",
        origin_url: str | None = None,
        drive_url: str | None = None,
        page_number: int | None = None,
    ) -> int:
        with db.connection_scope(self.settings) as connection:
            project = get_project_by_slug(connection, project_slug)
            if project is None:
                raise ValueError(f"Project not found: {project_slug}")

        return self.index_text_source_for_project(
            project_id=project.id,
            title=title,
            text=text,
            source_type=source_type,
            mime_type=mime_type,
            origin_url=origin_url,
            drive_url=drive_url,
            page_number=page_number,
        )

    def index_text_source_for_project(
        self,
        *,
        project_id: int,
        title: str,
        text: str,
        source_type: str,
        mime_type: str | None = "text/plain",
        origin_url: str | None = None,
        drive_url: str | None = None,
        page_number: int | None = None,
        drive_file_id: str | None = None,
        drive_modified_time: str | None = None,
        extractor_version: str | None = None,
        checksum: str | None = None,
    ) -> int:
        source_checksum = checksum or sha256(text.encode("utf-8")).hexdigest()
        embedding_profile_id = self.embeddings.profile_id

        with db.connection_scope(self.settings) as connection:
            project = get_project_by_id(connection, project_id)
            if project is None:
                raise ValueError(f"Project not found: {project_id}")

            source = create_source(
                connection,
                project_id=project.id,
                title=title,
                source_type=source_type,
                mime_type=mime_type,
                origin_url=origin_url,
                drive_url=drive_url,
                page_number=page_number,
                drive_file_id=drive_file_id,
                drive_modified_time=drive_modified_time,
                embedding_provider=self.embeddings.name,
                embedding_model=self.embeddings.model,
                embedding_dimension=self.embeddings.dimensions,
                embedding_profile_id=embedding_profile_id,
                extractor_version=extractor_version,
                checksum=source_checksum,
                status=SourceStatus.PENDING,
            )

            try:
                chunks = chunk_text(text)
                chunk_texts = [chunk.text for chunk in chunks]
                vectors = self.embeddings.embed_documents(chunk_texts) if chunk_texts else []

                self.vector_store.upsert_chunks(
                    project_id=project.id,
                    project_slug=project.slug,
                    source_id=source.id,
                    source_title=source.title,
                    source_type=source.source_type,
                    drive_url=source.drive_url,
                    page_number=source.page_number,
                    drive_file_id=source.drive_file_id,
                    extractor_version=source.extractor_version,
                    source_created_at=source.created_at.isoformat(),
                    chunks=chunks,
                    embeddings=vectors,
                )
                mark_source_indexed(connection, source.id)
            except Exception as exc:
                mark_source_failed(connection, source.id, str(exc))
                raise

            return source.id

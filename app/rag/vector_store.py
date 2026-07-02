import re
from dataclasses import dataclass
from hashlib import sha1
from typing import Protocol

import chromadb

from app.config import Settings, get_settings
from app.indexing.chunker import TextChunk


@dataclass(frozen=True)
class VectorSearchResult:
    text: str
    score: float
    metadata: dict[str, str | int | float | bool | None]


class VectorStore(Protocol):
    def add_chunks(
        self,
        *,
        project_id: int,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
        metadata: dict[str, str | int | float | bool | None],
    ) -> None:
        ...

    def upsert_chunks(
        self,
        *,
        project_id: int,
        project_slug: str,
        source_id: int,
        source_title: str,
        source_type: str,
        drive_url: str | None,
        page_number: int | None,
        drive_file_id: str | None,
        extractor_version: str | None,
        source_created_at: str,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> None:
        ...

    def search(
        self,
        *,
        project_id: int,
        query_embedding: list[float],
        limit: int,
    ) -> list[VectorSearchResult]:
        ...

    def delete_by_project(self, *, project_id: int) -> None:
        ...

    def delete_by_source(self, *, source_id: int) -> None:
        ...

    def count_by_project(self, *, project_id: int) -> int | None:
        ...


class ChromaVectorStore:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_local_directories()
        from app.rag.embeddings import get_embedding_provider

        self.embedding_profile_id = get_embedding_provider(self.settings).profile_id
        self.client = chromadb.PersistentClient(path=str(self.settings.chroma_path))
        self.collection = self.client.get_or_create_collection(
            name=_collection_name(self.embedding_profile_id),
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(
        self,
        *,
        project_id: int,
        project_slug: str,
        source_id: int,
        source_title: str,
        source_type: str = "unknown",
        drive_url: str | None = None,
        page_number: int | None = None,
        drive_file_id: str | None = None,
        extractor_version: str | None = None,
        source_created_at: str = "",
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.add_chunks(
            project_id=project_id,
            chunks=chunks,
            embeddings=embeddings,
            metadata={
                "project_slug": project_slug,
                "source_id": source_id,
                "source_title": source_title,
                "source_type": source_type,
                "drive_url": drive_url,
                "page_number": page_number,
                "drive_file_id": drive_file_id,
                "extractor_version": extractor_version,
                "source_created_at": source_created_at,
                "embedding_profile_id": self.embedding_profile_id,
            },
        )

    def add_chunks(
        self,
        *,
        project_id: int,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
        metadata: dict[str, str | int | float | bool | None],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        if not chunks:
            return

        source_id = metadata["source_id"]
        ids = [f"project-{project_id}:source-{source_id}:chunk-{chunk.index}" for chunk in chunks]
        metadatas = [
            {
                **_chroma_metadata(metadata),
                "project_id": project_id,
                "chunk_id": ids[chunk.index],
                "chunk_index": chunk.index,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
            }
            for chunk in chunks
        ]
        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=[chunk.text for chunk in chunks],
            metadatas=metadatas,
        )

    def search(
        self,
        *,
        project_id: int,
        query_embedding: list[float],
        limit: int,
    ) -> list[VectorSearchResult]:
        response = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            where={"project_id": project_id},
            include=["documents", "metadatas", "distances"],
        )

        documents = response.get("documents", [[]])[0]
        metadatas = response.get("metadatas", [[]])[0]
        distances = response.get("distances", [[]])[0]

        results: list[VectorSearchResult] = []
        for document, metadata, distance in zip(documents, metadatas, distances, strict=True):
            score = max(0.0, 1.0 - float(distance))
            results.append(
                VectorSearchResult(
                    text=document,
                    score=score,
                    metadata=dict(metadata or {}),
                )
            )
        return results

    def delete_by_project(self, *, project_id: int) -> None:
        _delete_where(self.collection, {"project_id": project_id})

    def delete_by_source(self, *, source_id: int) -> None:
        _delete_where(self.collection, {"source_id": source_id})

    def delete_by_drive_file(self, *, drive_file_id: str) -> None:
        _delete_where(self.collection, {"drive_file_id": drive_file_id})

    def count_by_project(self, *, project_id: int) -> int | None:
        try:
            result = self.collection.get(where={"project_id": project_id}, include=[])
            return len(result.get("ids", []))
        except Exception:
            return None


def _chroma_metadata(
    metadata: dict[str, str | int | float | bool | None],
) -> dict[str, str | int | float | bool]:
    return {key: value for key, value in metadata.items() if value is not None}


def _collection_name(profile_id: str) -> str:
    digest = sha1(profile_id.encode("utf-8")).hexdigest()[:12]
    safe_profile = re.sub(r"[^a-zA-Z0-9_-]+", "_", profile_id)[:32].strip("_")
    return f"research_chunks_{safe_profile}_{digest}"


def _delete_where(collection, where: dict[str, str | int]) -> None:
    try:
        collection.delete(where=where)
    except Exception:
        ids = collection.get(where=where, include=[]).get("ids", [])
        if ids:
            collection.delete(ids=ids)

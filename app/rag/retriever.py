from app import db
from app.config import Settings, get_settings
from app.projects import get_project_by_id, get_project_by_slug
from app.rag.citations import citation_object, format_citation
from app.rag.embeddings import EmbeddingProvider, get_embedding_provider
from app.rag.vector_store import ChromaVectorStore, VectorStore
from app.schemas import Citation, RetrievalResponse, SearchHit


class ResearchRetriever:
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

    def search(self, *, project_slug: str, query: str, limit: int = 5) -> list[SearchHit]:
        with db.connection_scope(self.settings) as connection:
            project = get_project_by_slug(connection, project_slug)
            if project is None:
                raise ValueError(f"Project not found: {project_slug}")

        query_embedding = self.embeddings.embed_query(query)
        vector_results = self.vector_store.search(
            project_id=project.id,
            query_embedding=query_embedding,
            limit=limit,
        )

        hits: list[SearchHit] = []
        for result in vector_results:
            metadata = result.metadata
            hits.append(
                SearchHit(
                    chunk_id=str(metadata["chunk_id"]),
                    text=result.text,
                    score=result.score,
                    citation=format_citation(metadata),
                    source_id=int(metadata["source_id"]),
                    source_title=str(metadata["source_title"]),
                    chunk_index=int(metadata["chunk_index"]),
                    metadata=metadata,
                )
            )
        return hits

    def retrieve(self, *, project_id: int, query: str, top_k: int = 5) -> RetrievalResponse:
        with db.connection_scope(self.settings) as connection:
            project = get_project_by_id(connection, project_id)
            if project is None:
                raise ValueError(f"Project not found: {project_id}")

        query_embedding = self.embeddings.embed_query(query)
        vector_results = self.vector_store.search(
            project_id=project.id,
            query_embedding=query_embedding,
            limit=top_k,
        )

        matching_chunks: list[SearchHit] = []
        citations: list[Citation] = []
        context_parts: list[str] = []

        for result in vector_results:
            metadata = result.metadata
            chunk = SearchHit(
                chunk_id=str(metadata["chunk_id"]),
                text=result.text,
                score=result.score,
                citation=format_citation(metadata),
                source_id=int(metadata["source_id"]),
                source_title=str(metadata["source_title"]),
                chunk_index=int(metadata["chunk_index"]),
                metadata=metadata,
            )
            matching_chunks.append(chunk)
            citations.append(Citation(**citation_object(text=result.text, metadata=metadata)))
            context_parts.append(f"[{chunk.citation}] {chunk.text}")

        return RetrievalResponse(
            project_id=project.id,
            query=query,
            answer_context="\n\n".join(context_parts),
            matching_chunks=matching_chunks,
            citations=citations,
        )

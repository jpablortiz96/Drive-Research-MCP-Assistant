from pathlib import Path

from app import db
from app.config import Settings
from app.indexing.indexer import Indexer
from app.projects import create_project
from app.rag.embeddings import MockEmbeddingProvider
from app.rag.retriever import ResearchRetriever
from app.rag.vector_store import ChromaVectorStore
from app.schemas import ProjectCreate


def make_settings(tmp_path: Path) -> Settings:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        auto_load_sample_data=False,
    )
    settings.ensure_local_directories()
    return settings


def test_retriever_searches_indexed_project(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    db.init_db(settings)

    with db.connection_scope(settings) as connection:
        create_project(
            connection,
            ProjectCreate(
                name="Test Project",
                slug="test-project",
                drive_folder_id="folder-123",
                description="Test project",
            ),
        )

    embeddings = MockEmbeddingProvider()
    vector_store = ChromaVectorStore(settings)
    indexer = Indexer(settings=settings, embeddings=embeddings, vector_store=vector_store)
    indexer.index_text_source(
        project_slug="test-project",
        title="Pricing Research",
        text=(
            "Customers asked for transparent pricing and reliable citations. "
            "The research workflow should preserve Drive source metadata."
        ),
    )

    retriever = ResearchRetriever(
        settings=settings,
        embeddings=embeddings,
        vector_store=vector_store,
    )
    results = retriever.search(
        project_slug="test-project",
        query="pricing citations",
        limit=3,
    )

    assert results
    assert results[0].source_title == "Pricing Research"
    assert "Pricing Research#chunk-" in results[0].citation


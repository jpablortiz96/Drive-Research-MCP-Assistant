from app import db
from app.config import Settings, get_settings
from app.indexing.indexer import Indexer
from app.projects import upsert_project
from app.schemas import ProjectCreate
from app.sources import list_sources_for_project

SAMPLE_DOCUMENTS = [
    {
        "title": "Interview with Jane Doe",
        "source_type": "interview_transcript",
        "drive_url": "https://drive.google.com/file/d/fake-interview-jane",
        "page_number": 3,
        "text": """
        Jane Doe said the research team loses time when evidence is split across Drive,
        notes, and isolated chat sessions. She wants every answer to carry citations
        back to the exact document and excerpt. Her strongest recommendation was to
        keep Google Drive as the source of truth while letting ChatGPT query project
        knowledge through MCP tools.
        """,
    },
    {
        "title": "AI Research Workflow News Article",
        "source_type": "news_article",
        "drive_url": "https://drive.google.com/file/d/fake-news-article",
        "page_number": None,
        "text": """
        A recent industry article described how consulting teams are adopting retrieval
        systems to reuse research materials across projects. The article emphasized
        governance, source traceability, and project-level isolation as the main reasons
        teams prefer retrieval-backed assistants over generic chatbot workflows.
        """,
    },
    {
        "title": "Knowledge Systems Book Excerpt",
        "source_type": "pdf_book_excerpt",
        "drive_url": "https://drive.google.com/file/d/fake-book-excerpt",
        "page_number": 42,
        "text": """
        The book excerpt explains that durable research systems need a stable record
        layer, a retrieval index, and a citation strategy. Teams should separate source
        storage from semantic indexes so documents remain auditable even as embedding
        models and retrieval algorithms change.
        """,
    },
    {
        "title": "Production Notes for MVP Demo",
        "source_type": "production_notes",
        "drive_url": "https://drive.google.com/file/d/fake-production-notes",
        "page_number": 1,
        "text": """
        The two-week MVP demo should show a user creating a project, indexing sample
        research files, asking a focused research question, and receiving cited chunks.
        The presenter should explain that Google Drive sync and production extractors
        are planned next, while the Step 0 backend already proves the architecture.
        """,
    },
    {
        "title": "Scanned Workshop Whiteboard",
        "source_type": "ocr_document",
        "drive_url": "https://drive.google.com/file/d/fake-ocr-whiteboard",
        "page_number": None,
        "text": """
        OCR notes from the workshop mention three launch risks: weak citations,
        confusing project boundaries, and unclear Drive ownership. The team agreed that
        the assistant should never feel like a standalone chatbot. It should act as a
        reusable backend that ChatGPT can call when a project needs evidence.
        """
    },
]


def load_sample_data(settings: Settings | None = None) -> None:
    active_settings = settings or get_settings()
    db.init_db(active_settings)

    with db.connection_scope(active_settings) as connection:
        project = upsert_project(
            connection,
            ProjectCreate(
                name="Demo Market Research",
                slug=active_settings.sample_project_slug,
                drive_folder_id="sample-drive-folder",
                description="Sample project used to demonstrate local retrieval.",
            ),
        )
        project_id = project.id

    load_sample_data_for_project(active_settings, project_id)


def load_sample_data_for_project(settings: Settings | None, project_id: int) -> int:
    active_settings = settings or get_settings()
    with db.connection_scope(active_settings) as connection:
        existing_sources = list_sources_for_project(connection, project_id)
        if existing_sources:
            return 0

    indexer = Indexer(settings=active_settings)
    indexed_count = 0
    for document in SAMPLE_DOCUMENTS:
        indexer.index_text_source_for_project(
            project_id=project_id,
            title=document["title"],
            text=document["text"],
            source_type=document["source_type"],
            mime_type="text/plain",
            origin_url=document["drive_url"],
            drive_url=document["drive_url"],
            page_number=document["page_number"],
        )
        indexed_count += 1
    return indexed_count

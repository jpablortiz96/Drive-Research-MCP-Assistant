from pathlib import Path

import fitz

from app import db
from app.config import Settings
from app.drive.client import DriveFile
from app.indexing.drive_indexer import DriveIndexer
from app.projects import create_project
from app.rag.retriever import ResearchRetriever
from app.schemas import ProjectCreate


class FakePdfDriveClient:
    def __init__(self, pdf_path: Path) -> None:
        self.pdf_path = pdf_path
        self.pdf_file = DriveFile(
            id="pdf-1",
            name="book_excerpt.pdf",
            mime_type="application/pdf",
            modified_time="2026-07-01T00:00:00Z",
            web_view_link="https://drive.google.com/file/d/pdf-1/view",
            parents=["folder-1"],
            source_type="pdf",
            is_supported=True,
        )

    def list_files_in_folder(self, folder_id: str, recursive: bool = True) -> list[DriveFile]:
        return [self.pdf_file]

    def download_file(self, file_id: str, destination_dir: str | Path) -> Path:
        destination = Path(destination_dir)
        destination.mkdir(parents=True, exist_ok=True)
        output_path = destination / self.pdf_path.name
        output_path.write_bytes(self.pdf_path.read_bytes())
        return output_path

    def export_google_workspace_file(
        self,
        file_id: str,
        mime_type: str,
        destination_dir: str | Path,
    ) -> Path:
        raise AssertionError("PDF test should not export Google Workspace files")

    def get_web_url(self, file_id: str) -> str:
        return "https://drive.google.com/file/d/pdf-1/view"


def make_settings(tmp_path: Path) -> Settings:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        drive_download_dir=tmp_path / "downloads",
        openai_api_key=None,
        auto_load_sample_data=False,
    )
    settings.ensure_local_directories()
    return settings


def create_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "The book excerpt says the warehouse event crossed midnight.")
    document.save(path)
    document.close()


def test_drive_pdf_indexing_preserves_page_number_in_citations(tmp_path: Path) -> None:
    pdf_path = tmp_path / "book_excerpt.pdf"
    create_pdf(pdf_path)
    settings = make_settings(tmp_path)
    db.init_db(settings)

    with db.connection_scope(settings) as connection:
        project = create_project(
            connection,
            ProjectCreate(
                name="PDF Project",
                drive_folder_id="folder-1",
                description="PDF test",
            ),
        )

    report = DriveIndexer(settings=settings, client=FakePdfDriveClient(pdf_path)).index_folder(
        project_id=project.id,
        drive_folder_id="folder-1",
    )
    retrieval = ResearchRetriever(settings=settings).retrieve(
        project_id=project.id,
        query="warehouse event crossed midnight",
        top_k=3,
    )

    assert report["indexed_files"] == 1
    assert report["pending_ocr_files"] == 0
    assert retrieval.citations
    assert retrieval.citations[0].page_number == 1

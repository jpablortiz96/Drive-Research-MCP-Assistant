from pathlib import Path

from app import db
from app.config import Settings
from app.drive.client import DriveFile
from app.indexing.drive_indexer import DriveIndexer
from app.projects import create_project
from app.schemas import ProjectCreate


class FakeDriveClient:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.supported = DriveFile(
            id="txt-1",
            name="interview.txt",
            mime_type="text/plain",
            modified_time="2026-07-01T00:00:00Z",
            web_view_link="https://drive.google.com/file/d/txt-1/view",
            parents=["folder-1"],
            source_type="text_file",
            is_supported=True,
        )
        self.unsupported = DriveFile(
            id="img-1",
            name="scan.png",
            mime_type="image/png",
            modified_time="2026-07-01T00:00:00Z",
            web_view_link="https://drive.google.com/file/d/img-1/view",
            parents=["folder-1"],
            source_type="unsupported",
            is_supported=False,
        )

    def list_files_in_folder(self, folder_id: str, recursive: bool = True) -> list[DriveFile]:
        assert folder_id == "folder-1"
        assert recursive is True
        return [self.supported, self.unsupported]

    def download_file(self, file_id: str, destination_dir: str | Path) -> Path:
        assert file_id == "txt-1"
        path = Path(destination_dir) / "interview.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "Interview transcript about Drive citations and reusable research indexing.",
            encoding="utf-8",
        )
        return path

    def export_google_workspace_file(
        self,
        file_id: str,
        mime_type: str,
        destination_dir: str | Path,
    ) -> Path:
        raise AssertionError("No Google Workspace files in this test")

    def get_web_url(self, file_id: str) -> str:
        return f"https://drive.google.com/file/d/{file_id}/view"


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


def test_drive_indexer_skips_unsupported_and_returns_report(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    db.init_db(settings)
    with db.connection_scope(settings) as connection:
        project = create_project(
            connection,
            ProjectCreate(
                name="Drive Project",
                drive_folder_id="folder-1",
                description="Drive test",
            ),
        )

    indexer = DriveIndexer(settings=settings, client=FakeDriveClient(tmp_path))

    report = indexer.index_folder(
        project_id=project.id,
        drive_folder_id="folder-1",
        recursive=True,
    )
    second_report = indexer.index_folder(
        project_id=project.id,
        drive_folder_id="folder-1",
        recursive=True,
    )

    assert report["total_files_seen"] == 2
    assert report["supported_files"] == 1
    assert report["unsupported_files"] == 1
    assert report["indexed_files"] == 1
    assert report["skipped_files"] == 0
    assert report["errors"] == []
    assert report["indexed_sources"][0]["file_id"] == "txt-1"
    assert report["indexed_sources"][0]["source_ids"]

    assert second_report["indexed_files"] == 0
    assert second_report["skipped_files"] == 1
    assert second_report["unsupported_files"] == 1

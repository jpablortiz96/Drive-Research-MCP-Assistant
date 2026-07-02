from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.config import Settings
from app.drive.client import DriveFile
from app.indexing.drive_indexer import DriveIndexer
from app.indexing.status import get_project_index_status
from app.main import app
from app.projects import create_project
from app.schemas import ProjectCreate


class FakeTextDriveClient:
    def __init__(self, text: str = "Jane Doe places the event on March 14.") -> None:
        self.text = text
        self.file = DriveFile(
            id="txt-1",
            name="interview.txt",
            mime_type="text/plain",
            modified_time="2026-07-01T00:00:00Z",
            web_view_link="https://drive.google.com/file/d/txt-1/view",
            parents=["folder-1"],
            source_type="text_file",
            is_supported=True,
        )

    def list_files_in_folder(self, folder_id: str, recursive: bool = True) -> list[DriveFile]:
        return [self.file]

    def download_file(self, file_id: str, destination_dir: str | Path) -> Path:
        path = Path(destination_dir) / "interview.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.text, encoding="utf-8")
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


def make_settings(tmp_path: Path, *, dimension: int = 64) -> Settings:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        drive_download_dir=tmp_path / "downloads",
        openai_api_key=None,
        embedding_provider="mock",
        mock_embedding_dimension=dimension,
        answer_engine_mode="mock",
        auto_load_sample_data=False,
    )
    settings.ensure_local_directories()
    return settings


def create_drive_project(settings: Settings) -> int:
    db.init_db(settings)
    with db.connection_scope(settings) as connection:
        project = create_project(
            connection,
            ProjectCreate(
                name="Hardening Project",
                drive_folder_id="folder-1",
                description="Embedding profile test",
            ),
        )
    return project.id


def test_index_status_needs_reindex_when_embedding_profile_differs(tmp_path: Path) -> None:
    old_settings = make_settings(tmp_path, dimension=64)
    project_id = create_drive_project(old_settings)
    DriveIndexer(settings=old_settings, client=FakeTextDriveClient()).index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
    )

    new_settings = make_settings(tmp_path, dimension=32)
    status = get_project_index_status(project_id=project_id, settings=new_settings)

    assert status["needs_reindex"] is True
    assert status["current_embedding_profile"] == "mock:mock-hashing:32"
    assert "mock:mock-hashing:64" in status["indexed_embedding_profiles"]


def test_drive_index_skip_logic_includes_embedding_profile(tmp_path: Path) -> None:
    old_settings = make_settings(tmp_path, dimension=64)
    project_id = create_drive_project(old_settings)
    first_report = DriveIndexer(settings=old_settings, client=FakeTextDriveClient()).index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
    )

    new_settings = make_settings(tmp_path, dimension=32)
    second_report = DriveIndexer(settings=new_settings, client=FakeTextDriveClient()).index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
    )
    third_report = DriveIndexer(settings=new_settings, client=FakeTextDriveClient()).index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
    )

    assert first_report["indexed_files"] == 1
    assert second_report["indexed_files"] == 1
    assert second_report["skipped_files"] == 0
    assert third_report["indexed_files"] == 0
    assert third_report["skipped_files"] == 1


def test_force_reindex_reindexes_existing_file(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, dimension=64)
    project_id = create_drive_project(settings)
    indexer = DriveIndexer(settings=settings, client=FakeTextDriveClient())
    indexer.index_folder(project_id=project_id, drive_folder_id="folder-1")

    report = indexer.index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
        force_reindex=True,
    )

    assert report["indexed_files"] == 1
    assert report["reindexed_files"] == 1
    assert report["embedding_profile_id"] == "mock:mock-hashing:64"


def test_ask_returns_clean_embedding_mismatch_error(monkeypatch, tmp_path: Path) -> None:
    old_settings = make_settings(tmp_path, dimension=64)
    project_id = create_drive_project(old_settings)
    DriveIndexer(settings=old_settings, client=FakeTextDriveClient()).index_folder(
        project_id=project_id,
        drive_folder_id="folder-1",
    )

    new_settings = make_settings(tmp_path, dimension=32)
    monkeypatch.setattr("app.main.get_settings", lambda: new_settings)

    with TestClient(app) as client:
        response = client.post(
            f"/projects/{project_id}/ask",
            json={
                "question": "Find conflicting accounts about the event date.",
                "answer_style": "conflicts",
                "top_k": 8,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["error"] is True
    assert payload["code"] == "EMBEDDING_PROFILE_MISMATCH"
    assert payload["current_embedding_profile"] == "mock:mock-hashing:32"
    assert payload["indexed_embedding_profile"] == "mock:mock-hashing:64"

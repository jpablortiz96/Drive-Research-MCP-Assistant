from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_project_sample_index_and_search(monkeypatch, tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        auto_load_sample_data=False,
    )
    settings.ensure_local_directories()
    monkeypatch.setattr("app.main.get_settings", lambda: settings)

    with TestClient(app) as client:
        create_response = client.post(
            "/projects",
            json={
                "name": "Client Research",
                "description": "Research workspace",
                "drive_folder_id": "drive-folder-1",
            },
        )
        project = create_response.json()

        sample_response = client.post(f"/projects/{project['id']}/sample-index")
        search_response = client.post(
            f"/projects/{project['id']}/search",
            json={"query": "What launch risks are mentioned?", "top_k": 3},
        )

    assert create_response.status_code == 201
    assert sample_response.status_code == 200
    assert sample_response.json()["sources_indexed"] == 5
    assert search_response.status_code == 200
    payload = search_response.json()
    assert payload["answer_context"]
    assert payload["matching_chunks"]
    assert payload["citations"][0]["drive_url"].startswith("https://drive.google.com/")

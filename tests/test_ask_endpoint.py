from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_ask_endpoint_works_without_openai(monkeypatch, tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        answer_engine_mode="mock",
        auto_load_sample_data=False,
    )
    settings.ensure_local_directories()
    monkeypatch.setattr("app.main.get_settings", lambda: settings)

    with TestClient(app) as client:
        create_response = client.post(
            "/projects",
            json={
                "name": "Ask Test Project",
                "description": "Ask endpoint test",
                "drive_folder_id": "folder-1",
            },
        )
        project = create_response.json()
        client.post(f"/projects/{project['id']}/sample-index")
        ask_response = client.post(
            f"/projects/{project['id']}/ask",
            json={
                "question": "Find conflicting accounts about launch risks and cite the sources",
                "answer_style": "conflicts",
                "top_k": 8,
            },
        )

    assert ask_response.status_code == 200
    payload = ask_response.json()
    assert payload["answer"]
    assert payload["citations"]
    assert payload["conflicts"]
    assert payload["retrieval_debug"]["answer_engine"] == "mock"

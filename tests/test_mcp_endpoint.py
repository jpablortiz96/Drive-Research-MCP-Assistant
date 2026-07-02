from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def make_settings(tmp_path: Path, *, require_api_key: bool = False) -> Settings:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        drive_download_dir=tmp_path / "downloads",
        openai_api_key=None,
        embedding_provider="mock",
        answer_engine_mode="mock",
        auto_load_sample_data=False,
        mcp_require_api_key=require_api_key,
        mcp_api_key="test-key" if require_api_key else None,
    )
    settings.ensure_local_directories()
    return settings


def rpc(method: str, params: dict | None = None, request_id: str = "1") -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}


def tool_call(name: str, arguments: dict, request_id: str = "tool") -> dict:
    return rpc(
        "tools/call",
        {"name": name, "arguments": arguments},
        request_id,
    )


def test_mcp_status(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        response = client.get("/mcp/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "ask_project" in payload["tools"]
    assert payload["mcp_path"] == "/mcp"


def test_mcp_tools_list(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post("/mcp", json=rpc("tools/list"))

    assert response.status_code == 200
    payload = response.json()
    tool_names = {tool["name"] for tool in payload["result"]["tools"]}
    assert "ask_project" in tool_names
    assert "reindex_project" in tool_names


def test_mcp_tools_call_ask_project(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        project = client.post(
            "/projects",
            json={
                "name": "MCP Project",
                "description": "MCP ask test",
                "drive_folder_id": "folder-1",
            },
        ).json()
        client.post(f"/projects/{project['id']}/sample-index")
        response = client.post(
            "/mcp",
            json=tool_call(
                "ask_project",
                {
                    "project_id": str(project["id"]),
                    "question": "What launch risks are mentioned?",
                    "answer_style": "research_brief",
                    "top_k": 5,
                },
            ),
        )

    assert response.status_code == 200
    result = response.json()["result"]
    structured = result["structuredContent"]
    assert isinstance(structured, dict)
    assert structured["answer"]
    assert structured["citations"]
    assert result["isError"] is False


def test_mcp_list_projects_structured_content_is_dict(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        client.post(
            "/projects",
            json={
                "name": "MCP Project",
                "description": "MCP list test",
                "drive_folder_id": "folder-1",
            },
        )
        response = client.post("/mcp", json=tool_call("list_projects", {}))

    assert response.status_code == 200
    structured = response.json()["result"]["structuredContent"]
    assert isinstance(structured, dict)
    assert "projects" in structured
    assert isinstance(structured["projects"], list)
    assert structured["projects"][0]["id"] == "1"


def test_mcp_list_project_sources_structured_content_is_dict(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        project = client.post(
            "/projects",
            json={
                "name": "MCP Sources Project",
                "description": "MCP sources test",
                "drive_folder_id": "folder-1",
            },
        ).json()
        client.post(f"/projects/{project['id']}/sample-index")
        response = client.post(
            "/mcp",
            json=tool_call("list_project_sources", {"project_id": str(project["id"])}),
        )

    assert response.status_code == 200
    structured = response.json()["result"]["structuredContent"]
    assert isinstance(structured, dict)
    assert structured["project_id"] == str(project["id"])
    assert "sources" in structured
    assert isinstance(structured["sources"], list)
    assert "source_id" in structured["sources"][0]


def test_every_mcp_tool_call_returns_dict_structured_content(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))
    tool_arguments = {
        "list_projects": {},
        "ask_project": {
            "project_id": "9999",
            "question": "Anything?",
            "answer_style": "research_brief",
        },
        "search_project_sources": {"project_id": "9999", "query": "anything"},
        "find_conflicting_accounts": {"project_id": "9999", "topic": "anything"},
        "get_documentary_quotes": {"project_id": "9999", "topic": "anything"},
        "summarize_topic_sources": {"project_id": "9999", "topic": "anything"},
        "list_project_sources": {"project_id": "9999"},
        "index_drive_project": {"project_id": "9999"},
        "get_index_status": {"project_id": "9999"},
        "reindex_project": {"project_id": "9999"},
    }

    with TestClient(app) as client:
        for tool_name, arguments in tool_arguments.items():
            response = client.post("/mcp", json=tool_call(tool_name, arguments, tool_name))
            assert response.status_code == 200
            structured = response.json()["result"]["structuredContent"]
            assert isinstance(structured, dict), tool_name


def test_mcp_invalid_project_clean_error(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post(
            "/mcp",
            json=tool_call(
                "ask_project",
                {
                    "project_id": "9999",
                    "question": "Anything?",
                    "answer_style": "research_brief",
                },
            ),
        )

    assert response.status_code == 200
    result = response.json()["result"]
    assert isinstance(result["structuredContent"], dict)
    assert result["isError"] is True
    assert result["structuredContent"]["code"] == "PROJECT_NOT_FOUND"


def test_mcp_invalid_tool_clean_error_structured_content_dict(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("app.main.get_settings", lambda: make_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post("/mcp", json=tool_call("not_a_real_tool", {}))

    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is True
    assert isinstance(result["structuredContent"], dict)
    assert result["structuredContent"]["code"] == "TOOL_NOT_FOUND"


def test_mcp_api_key_required(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: make_settings(tmp_path, require_api_key=True),
    )

    with TestClient(app) as client:
        unauthorized = client.post("/mcp", json=rpc("tools/list"))
        authorized = client.post(
            "/mcp",
            json=rpc("tools/list"),
            headers={"X-MCP-API-Key": "test-key"},
        )

    assert unauthorized.status_code == 401
    assert unauthorized.json()["code"] == "UNAUTHORIZED"
    assert authorized.status_code == 200
    assert authorized.json()["result"]["tools"]

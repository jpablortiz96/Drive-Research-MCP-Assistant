import json
from typing import Any

from app.config import Settings, get_settings
from app.mcp.adapter import normalize_structured_content
from app.mcp.tools import TOOL_FUNCTIONS, call_tool

PROTOCOL_VERSION = "2024-11-05"


def mcp_status(settings: Settings | None = None) -> dict[str, object]:
    active_settings = settings or get_settings()
    return {
        "status": "ok",
        "server": active_settings.mcp_server_name,
        "mcp_path": "/mcp",
        "tools": sorted(TOOL_FUNCTIONS.keys()),
        "local_url": "http://127.0.0.1:8000/mcp",
        "public_url_example": "https://your-subdomain.ngrok.app/mcp",
        "transport": "HTTP JSON-RPC 2.0 subset: initialize, tools/list, tools/call",
    }


def handle_mcp_request(payload: dict[str, Any], settings: Settings | None = None) -> dict[str, Any]:
    active_settings = settings or get_settings()
    request_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    if payload.get("jsonrpc") != "2.0":
        return _error(request_id, -32600, "Invalid Request", "jsonrpc must be '2.0'")

    if method == "initialize":
        return _result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": active_settings.mcp_server_name,
                    "version": "0.1.0",
                },
            },
        )

    if method == "tools/list":
        return _result(request_id, {"tools": tool_definitions()})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            return _error(request_id, -32602, "Invalid params", "tools/call requires name")
        if not isinstance(arguments, dict):
            return _error(request_id, -32602, "Invalid params", "arguments must be an object")
        tool_result = call_tool(name, arguments, active_settings)
        structured_content = normalize_structured_content(name, tool_result)
        is_error = bool(structured_content.get("error"))
        return _result(
            request_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            structured_content,
                            ensure_ascii=False,
                            default=str,
                        ),
                    }
                ],
                "structuredContent": structured_content,
                "isError": is_error,
            },
        )

    return _error(request_id, -32601, "Method not found", f"Unsupported method: {method}")


def tool_definitions() -> list[dict[str, Any]]:
    return [
        _tool(
            "list_projects",
            "List indexed research projects.",
            {},
            [],
        ),
        _tool(
            "ask_project",
            "Generate a cited research answer for a project.",
            {
                "project_id": {"type": "string"},
                "question": {"type": "string"},
                "answer_style": {
                    "type": "string",
                    "enum": [
                        "research_brief",
                        "facts",
                        "conflicts",
                        "quotes",
                        "timeline",
                        "source_strength",
                    ],
                    "default": "research_brief",
                },
                "top_k": {"type": "integer", "default": 8},
            },
            ["project_id", "question"],
        ),
        _tool(
            "search_project_sources",
            "Search project sources and return matching chunks and citations.",
            {
                "project_id": {"type": "string"},
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 5},
            },
            ["project_id", "query"],
        ),
        _topic_tool("find_conflicting_accounts", "Find conflicting accounts.", "topic"),
        _topic_tool("get_documentary_quotes", "Find documentary quote candidates.", "topic"),
        _topic_tool("summarize_topic_sources", "Summarize project sources for a topic.", "topic"),
        _tool(
            "list_project_sources",
            "List indexed sources for a project.",
            {"project_id": {"type": "string"}},
            ["project_id"],
        ),
        _tool(
            "index_drive_project",
            "Index a project's Google Drive folder.",
            {
                "project_id": {"type": "string"},
                "recursive": {"type": "boolean", "default": True},
                "force_reindex": {"type": "boolean", "default": False},
                "drive_folder_id": {"type": "string"},
            },
            ["project_id"],
        ),
        _tool(
            "get_index_status",
            "Return embedding profile and source index status.",
            {"project_id": {"type": "string"}},
            ["project_id"],
        ),
        _tool(
            "reindex_project",
            "Force reindex a project's Drive folder.",
            {
                "project_id": {"type": "string"},
                "recursive": {"type": "boolean", "default": True},
            },
            ["project_id"],
        ),
    ]


def _topic_tool(name: str, description: str, topic_name: str) -> dict[str, Any]:
    return _tool(
        name,
        description,
        {
            "project_id": {"type": "string"},
            topic_name: {"type": "string"},
            "top_k": {"type": "integer", "default": 10},
        },
        ["project_id", topic_name],
    )


def _tool(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str],
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(
    request_id: Any,
    code: int,
    message: str,
    data: str | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}

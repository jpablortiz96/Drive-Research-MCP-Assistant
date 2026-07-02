from typing import Any


def normalize_structured_content(tool_name: str, value: Any) -> dict[str, Any]:
    """Return MCP structuredContent with an object root.

    ChatGPT connector validation rejects arrays and scalars at the structuredContent
    root, so this adapter preserves the payload while wrapping non-dict values.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        if tool_name == "list_projects":
            return {"projects": value}
        if tool_name == "list_project_sources":
            return {"sources": value}
        if tool_name == "tools/list":
            return {"tools": value}
        return {"items": value}
    return {"result": value}

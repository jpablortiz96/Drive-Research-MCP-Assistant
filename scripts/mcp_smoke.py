import argparse
import json
import sys
from typing import Any

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test the local MCP JSON-RPC endpoint.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--api-key", default=None)
    args = parser.parse_args()

    headers = {"Content-Type": "application/json"}
    if args.api_key:
        headers["X-MCP-API-Key"] = args.api_key

    base_url = args.base_url.rstrip("/")
    mcp_url = f"{base_url}/mcp"

    checks = [
        ("status", lambda: _status(base_url, headers)),
        ("tools/list", lambda: _rpc(mcp_url, "tools/list", {}, headers)),
        ("list_projects", lambda: _tool(mcp_url, "list_projects", {}, headers)),
        (
            "list_project_sources",
            lambda: _tool(
                mcp_url,
                "list_project_sources",
                {"project_id": args.project_id},
                headers,
            ),
        ),
        (
            "ask_project",
            lambda: _tool(
                mcp_url,
                "ask_project",
                {
                    "project_id": args.project_id,
                    "question": (
                        "Find conflicting accounts about the event date and cite the sources"
                    ),
                    "answer_style": "conflicts",
                    "top_k": 8,
                },
                headers,
            ),
        ),
        (
            "find_conflicting_accounts",
            lambda: _tool(
                mcp_url,
                "find_conflicting_accounts",
                {
                    "project_id": args.project_id,
                    "topic": "the event date",
                    "top_k": 8,
                },
                headers,
            ),
        ),
    ]

    all_passed = True
    for name, fn in checks:
        try:
            result = fn()
            _validate(name, result)
            print(f"PASS {name}")
        except Exception as exc:
            all_passed = False
            print(f"FAIL {name}: {exc}")

    return 0 if all_passed else 1


def _status(base_url: str, headers: dict[str, str]) -> dict[str, Any]:
    response = httpx.get(f"{base_url}/mcp/status", headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def _rpc(
    mcp_url: str,
    method: str,
    params: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    response = httpx.post(
        mcp_url,
        headers=headers,
        json={"jsonrpc": "2.0", "id": method, "method": method, "params": params},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        raise RuntimeError(payload["error"])
    return payload["result"]


def _tool(
    mcp_url: str,
    name: str,
    arguments: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    result = _rpc(
        mcp_url,
        "tools/call",
        {"name": name, "arguments": arguments},
        headers,
    )
    structured = result.get("structuredContent")
    if structured is None:
        raise AssertionError(f"{name} did not include structuredContent")
    if not isinstance(structured, dict):
        raise AssertionError(f"{name} structuredContent was not a JSON object")
    if structured.get("error"):
        raise RuntimeError(json.dumps(structured))
    return structured


def _validate(name: str, result: dict[str, Any]) -> None:
    if name == "status" and "ask_project" not in result.get("tools", []):
        raise AssertionError("status did not include ask_project")
    if name == "tools/list" and not result.get("tools"):
        raise AssertionError("tools/list returned no tools")
    if name == "list_projects" and "projects" not in result:
        raise AssertionError("list_projects returned no projects field")
    if name == "list_project_sources" and "sources" not in result:
        raise AssertionError("list_project_sources returned no sources field")
    if name == "ask_project":
        if not result.get("citations"):
            raise AssertionError("ask_project returned no citations")
        if "source_links" not in result:
            raise AssertionError("ask_project returned no source_links field")
    if name == "find_conflicting_accounts" and "conflicts" not in result:
        raise AssertionError("find_conflicting_accounts returned no conflicts field")


if __name__ == "__main__":
    sys.exit(main())

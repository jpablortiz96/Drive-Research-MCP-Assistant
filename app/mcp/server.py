"""Placeholder MCP server module for future ChatGPT integration.

Step 0 defines the Python tool functions and proves retrieval locally. A later step
should package this as a real MCP server for ChatGPT Desktop / ChatGPT Apps, including
transport configuration, auth decisions, install docs, and end-to-end registration.
"""

from app.config import Settings, get_settings
from app.mcp.tools import (
    ask_project,
    find_conflicting_accounts,
    find_event_mentions,
    get_documentary_quotes,
    list_indexed_projects,
    search_project_sources,
    summarize_topic_sources,
)


def create_mcp_server(settings: Settings | None = None):
    """Create a local FastMCP server wrapper around Step 0 tools.

    TODO Step 1:
    - Decide the supported MCP transport for ChatGPT Desktop / Apps.
    - Add auth and project access controls before exposing real Drive-backed data.
    - Add packaging and configuration instructions for the ChatGPT MCP client.
    """
    active_settings = settings or get_settings()

    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("Install the 'mcp' package to run the MCP server") from exc

    server = FastMCP("drive-research-mcp-assistant")

    @server.tool()
    def list_projects() -> dict[str, object]:
        """List indexed research projects."""
        return list_indexed_projects(active_settings)

    @server.tool()
    def search_project(project_id: str, query: str, top_k: int = 5) -> dict[str, object]:
        """Search a project knowledge base and return cited chunks."""
        return search_project_sources(project_id, query, top_k, active_settings)

    @server.tool()
    def ask(
        project_id: str,
        question: str,
        answer_style: str = "research_brief",
    ) -> dict[str, object]:
        """Generate a cited research answer for a project."""
        return ask_project(project_id, question, answer_style, 8, active_settings)

    @server.tool()
    def find_events(project_id: str, event: str, top_k: int = 10) -> dict[str, object]:
        """Find event mentions in indexed sources."""
        return find_event_mentions(project_id, event, top_k, active_settings)

    @server.tool()
    def summarize_topic(project_id: str, topic: str, top_k: int = 10) -> dict[str, object]:
        """Return topic evidence for ChatGPT to summarize."""
        return summarize_topic_sources(project_id, topic, top_k, active_settings)

    @server.tool()
    def find_conflicts(project_id: str, topic: str, top_k: int = 10) -> dict[str, object]:
        """Return evidence for comparing conflicting accounts."""
        return find_conflicting_accounts(project_id, topic, top_k, active_settings)

    @server.tool()
    def documentary_quotes(project_id: str, topic: str, top_k: int = 10) -> dict[str, object]:
        """Return quote-worthy cited excerpts."""
        return get_documentary_quotes(project_id, topic, top_k, active_settings)

    return server


def main() -> None:
    create_mcp_server().run()


if __name__ == "__main__":
    main()

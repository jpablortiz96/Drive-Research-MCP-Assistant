from collections.abc import Callable
from datetime import datetime
from typing import Any

from app import db
from app.config import Settings, get_settings
from app.indexing.drive_indexer import DriveIndexer
from app.indexing.status import EmbeddingProfileMismatchError, get_project_index_status
from app.projects import get_project_by_id, list_projects
from app.rag.answer_engine import AnswerEngine
from app.rag.retriever import ResearchRetriever
from app.schemas import AskRequest
from app.sources import list_sources_for_project

ToolFunction = Callable[..., dict[str, Any] | list[dict[str, Any]]]


class ToolError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)

    def to_dict(self) -> dict[str, object]:
        return {"error": True, "code": self.code, "message": self.message}


def list_indexed_projects(settings: Settings | None = None) -> dict[str, Any]:
    active_settings = settings or get_settings()
    with db.connection_scope(active_settings) as connection:
        projects = [
            {
                "id": str(project.id),
                "name": project.name,
                "slug": project.slug,
                "drive_folder_id": project.drive_folder_id,
                "created_at": project.created_at.isoformat(),
            }
            for project in list_projects(connection)
        ]
    return {"projects": projects}


def search_project_sources(
    project_id: str,
    query: str,
    top_k: int = 5,
    settings: Settings | None = None,
) -> dict[str, Any]:
    active_settings = settings or get_settings()
    _ensure_project_exists(active_settings, int(project_id))
    retriever = ResearchRetriever(settings=active_settings)
    return retriever.retrieve(
        project_id=int(project_id),
        query=query,
        top_k=top_k,
    ).model_dump()


def ask_project(
    project_id: str,
    question: str,
    answer_style: str = "research_brief",
    top_k: int = 8,
    settings: Settings | None = None,
) -> dict[str, Any]:
    active_settings = settings or get_settings()
    _ensure_project_exists(active_settings, int(project_id))
    engine = AnswerEngine(settings=active_settings)
    try:
        return engine.ask(
            project_id=int(project_id),
            request=AskRequest(question=question, answer_style=answer_style, top_k=top_k),
        ).model_dump()
    except EmbeddingProfileMismatchError as exc:
        return exc.to_error_response()


def find_event_mentions(
    project_id: str,
    event: str,
    top_k: int = 10,
    settings: Settings | None = None,
) -> dict[str, Any]:
    return search_project_sources(
        project_id=project_id,
        query=f"mentions of event: {event}",
        top_k=top_k,
        settings=settings,
    )


def summarize_topic_sources(
    project_id: str,
    topic: str,
    top_k: int = 10,
    settings: Settings | None = None,
) -> dict[str, Any]:
    return ask_project(
        project_id=project_id,
        question=f"Summarize everything we know about this topic: {topic}",
        answer_style="research_brief",
        top_k=top_k,
        settings=settings,
    )


def find_conflicting_accounts(
    project_id: str,
    topic: str,
    top_k: int = 10,
    settings: Settings | None = None,
) -> dict[str, Any]:
    return ask_project(
        project_id=project_id,
        question=f"Find conflicting accounts about: {topic}",
        answer_style="conflicts",
        top_k=top_k,
        settings=settings,
    )


def get_documentary_quotes(
    project_id: str,
    topic: str,
    top_k: int = 10,
    settings: Settings | None = None,
) -> dict[str, Any]:
    return ask_project(
        project_id=project_id,
        question=f"What quotes would work well in a documentary about: {topic}",
        answer_style="quotes",
        top_k=top_k,
        settings=settings,
    )


def list_project_sources(
    project_id: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    active_settings = settings or get_settings()
    numeric_project_id = int(project_id)
    _ensure_project_exists(active_settings, numeric_project_id)
    with db.connection_scope(active_settings) as connection:
        sources = list_sources_for_project(connection, numeric_project_id)
    return {
        "project_id": str(numeric_project_id),
        "sources": [
            {
                "source_id": str(source.id),
                "title": source.title,
                "source_type": source.source_type,
                "drive_url": source.drive_url,
                "embedding_profile_id": source.embedding_profile_id,
                "indexed_at": source.updated_at.isoformat(),
            }
            for source in sources
        ],
    }


def index_drive_project(
    project_id: str,
    recursive: bool = True,
    force_reindex: bool = False,
    drive_folder_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    active_settings = settings or get_settings()
    project = _get_project_or_raise(active_settings, int(project_id))
    folder_id = drive_folder_id or project.drive_folder_id
    if not folder_id:
        raise ToolError("MISSING_DRIVE_FOLDER", "Project has no drive_folder_id")
    return DriveIndexer(settings=active_settings).index_folder(
        project_id=project.id,
        drive_folder_id=folder_id,
        recursive=recursive,
        force_reindex=force_reindex,
    )


def get_index_status(
    project_id: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    active_settings = settings or get_settings()
    numeric_project_id = int(project_id)
    _ensure_project_exists(active_settings, numeric_project_id)
    return _jsonable(
        get_project_index_status(
            project_id=numeric_project_id,
            settings=active_settings,
        )
    )


def reindex_project(
    project_id: str,
    recursive: bool = True,
    settings: Settings | None = None,
) -> dict[str, Any]:
    return index_drive_project(
        project_id=project_id,
        recursive=recursive,
        force_reindex=True,
        settings=settings,
    )


def call_tool(
    name: str,
    arguments: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    active_arguments = arguments or {}
    tool = TOOL_FUNCTIONS.get(name)
    if tool is None:
        return clean_error("TOOL_NOT_FOUND", f"Unknown MCP tool: {name}")

    try:
        return _jsonable(tool(settings=settings or get_settings(), **active_arguments))
    except ToolError as exc:
        return exc.to_dict()
    except ValueError as exc:
        return clean_error("INVALID_ARGUMENT", str(exc))
    except Exception as exc:
        return clean_error("TOOL_ERROR", str(exc))


def clean_error(code: str, message: str) -> dict[str, object]:
    return {"error": True, "code": code, "message": message}


def _ensure_project_exists(settings: Settings, project_id: int) -> None:
    _get_project_or_raise(settings, project_id)


def _get_project_or_raise(settings: Settings, project_id: int):
    with db.connection_scope(settings) as connection:
        project = get_project_by_id(connection, project_id)
    if project is None:
        raise ToolError("PROJECT_NOT_FOUND", "Project not found")
    return project


def _jsonable(value):
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


TOOL_FUNCTIONS: dict[str, ToolFunction] = {
    "list_projects": list_indexed_projects,
    "ask_project": ask_project,
    "search_project_sources": search_project_sources,
    "find_conflicting_accounts": find_conflicting_accounts,
    "get_documentary_quotes": get_documentary_quotes,
    "summarize_topic_sources": summarize_topic_sources,
    "list_project_sources": list_project_sources,
    "index_drive_project": index_drive_project,
    "get_index_status": get_index_status,
    "reindex_project": reindex_project,
}

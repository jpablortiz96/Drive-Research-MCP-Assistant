import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from app import db
from app.config import Settings, get_settings
from app.drive.auth import get_auth_status
from app.drive.client import GoogleDriveClient
from app.drive.sync import DriveSyncService
from app.indexing.drive_indexer import DriveIndexer
from app.indexing.sample_loader import load_sample_data, load_sample_data_for_project
from app.indexing.status import EmbeddingProfileMismatchError, get_project_index_status
from app.mcp.jsonrpc import handle_mcp_request, mcp_status
from app.projects import create_project, get_project_by_id, get_project_by_slug, list_projects
from app.rag.answer_engine import AnswerEngine
from app.rag.embeddings import get_embedding_provider
from app.rag.retriever import ResearchRetriever
from app.rag.vector_store import ChromaVectorStore
from app.schemas import (
    AskRequest,
    AskResponse,
    DriveAuthStatus,
    DriveIndexRequest,
    HealthResponse,
    IndexStatusResponse,
    ProjectCreate,
    ProjectRead,
    ProjectReindexRequest,
    RetrievalResponse,
    SearchRequest,
    SearchResponse,
    SourceRead,
)
from app.sources import list_sources_for_project


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db.init_db(settings)
    if settings.auto_load_sample_data:
        load_sample_data(settings)
    app.state.settings = settings
    yield


app = FastAPI(title="Drive Research MCP Assistant", version="0.1.0", lifespan=lifespan)


def get_retriever(settings: Settings | None = None) -> ResearchRetriever:
    active_settings = settings or get_settings()
    return ResearchRetriever(
        settings=active_settings,
        embeddings=get_embedding_provider(active_settings),
        vector_store=ChromaVectorStore(active_settings),
    )


def get_answer_engine(settings: Settings | None = None) -> AnswerEngine:
    active_settings = settings or get_settings()
    return AnswerEngine(settings=active_settings)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        embedding_provider=settings.embedding_provider_name,
        sample_data_enabled=settings.auto_load_sample_data,
    )


@app.get("/drive/auth/status", response_model=DriveAuthStatus)
def drive_auth_status() -> DriveAuthStatus:
    return DriveAuthStatus(**get_auth_status(get_settings()))


@app.get("/mcp/status")
def mcp_server_status() -> dict[str, object]:
    return mcp_status(get_settings())


@app.options("/mcp")
def mcp_options() -> Response:
    return Response(
        status_code=204,
        headers={
            "Allow": "OPTIONS, POST",
            "Access-Control-Allow-Methods": "OPTIONS, POST",
            "Access-Control-Allow-Headers": "Content-Type, X-MCP-API-Key",
        },
    )


@app.post("/mcp")
async def mcp_endpoint(request: Request) -> JSONResponse:
    settings = get_settings()
    if settings.mcp_require_api_key:
        supplied_key = request.headers.get("X-MCP-API-Key")
        if not settings.mcp_api_key or supplied_key != settings.mcp_api_key:
            return JSONResponse(
                status_code=401,
                content={
                    "error": True,
                    "code": "UNAUTHORIZED",
                    "message": "Missing or invalid MCP API key.",
                },
            )

    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            },
        )
    return JSONResponse(content=handle_mcp_request(payload, settings))


@app.get("/projects", response_model=list[ProjectRead])
def projects() -> list[ProjectRead]:
    with db.connection_scope(get_settings()) as connection:
        return [ProjectRead(**project.__dict__) for project in list_projects(connection)]


@app.post("/projects", response_model=ProjectRead, status_code=201)
def create_research_project(project: ProjectCreate) -> ProjectRead:
    try:
        with db.connection_scope(get_settings()) as connection:
            created = create_project(connection, project)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Project already exists") from exc
    return ProjectRead(**created.__dict__)


@app.get("/projects/{project_id}", response_model=ProjectRead)
def project_detail(project_id: int) -> ProjectRead:
    with db.connection_scope(get_settings()) as connection:
        project = get_project_by_id(connection, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return ProjectRead(**project.__dict__)


@app.get("/projects/{project_slug}/sources", response_model=list[SourceRead])
def project_sources(project_slug: str) -> list[SourceRead]:
    with db.connection_scope(get_settings()) as connection:
        project = get_project_by_slug(connection, project_slug)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return [
            SourceRead(**{**source.__dict__, "status": source.status.value})
            for source in list_sources_for_project(connection, project.id)
        ]


@app.get("/drive/folders/{folder_id}/files")
def drive_folder_files(folder_id: str, recursive: bool = True) -> dict[str, object]:
    try:
        return DriveSyncService(GoogleDriveClient(settings=get_settings())).preview_folder(
            folder_id=folder_id,
            recursive=recursive,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to list Drive folder: {exc}") from exc


@app.post("/projects/{project_id}/sample-index")
def sample_index_project(project_id: int) -> dict[str, int | str]:
    settings = get_settings()
    with db.connection_scope(settings) as connection:
        project = get_project_by_id(connection, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

    indexed_count = load_sample_data_for_project(settings, project_id)
    return {"status": "indexed", "project_id": project_id, "sources_indexed": indexed_count}


@app.post("/projects/{project_id}/search", response_model=RetrievalResponse)
def search_project(project_id: int, request: SearchRequest) -> RetrievalResponse:
    retriever = get_retriever()
    try:
        return retriever.retrieve(
            project_id=project_id,
            query=request.query,
            top_k=request.limit or request.top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/ask")
def ask_project(project_id: int, request: AskRequest) -> AskResponse | dict[str, object]:
    try:
        return get_answer_engine().ask(project_id=project_id, request=request)
    except EmbeddingProfileMismatchError as exc:
        return exc.to_error_response()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/drive-index")
def drive_index_project(
    project_id: int,
    request: DriveIndexRequest | None = None,
) -> dict[str, object]:
    settings = get_settings()
    with db.connection_scope(settings) as connection:
        project = get_project_by_id(connection, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

    body = request or DriveIndexRequest()
    folder_id = body.drive_folder_id or project.drive_folder_id
    if not folder_id:
        raise HTTPException(
            status_code=400,
            detail="Project has no drive_folder_id. Provide drive_folder_id in the request body.",
        )

    try:
        return DriveIndexer(settings=settings).index_folder(
            project_id=project_id,
            drive_folder_id=folder_id,
            recursive=body.recursive,
            force_reindex=body.force_reindex,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Drive indexing failed: {exc}") from exc


@app.post("/projects/{project_id}/reindex")
def reindex_project(
    project_id: int,
    request: ProjectReindexRequest | None = None,
) -> dict[str, object]:
    settings = get_settings()
    body = request or ProjectReindexRequest()
    with db.connection_scope(settings) as connection:
        project = get_project_by_id(connection, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if not project.drive_folder_id:
            raise HTTPException(status_code=400, detail="Project has no drive_folder_id")

    try:
        return DriveIndexer(settings=settings).index_folder(
            project_id=project_id,
            drive_folder_id=project.drive_folder_id,
            recursive=body.recursive,
            force_reindex=body.force,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Project reindex failed: {exc}") from exc


@app.get("/projects/{project_id}/index-status", response_model=IndexStatusResponse)
def project_index_status(project_id: int) -> IndexStatusResponse:
    with db.connection_scope(get_settings()) as connection:
        project = get_project_by_id(connection, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
    return IndexStatusResponse(**get_project_index_status(project_id=project_id))


@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest) -> SearchResponse:
    retriever = get_retriever()
    if request.project_slug is None:
        raise HTTPException(status_code=422, detail="project_slug is required for /search")
    try:
        results = retriever.search(
            project_slug=request.project_slug,
            query=request.query,
            limit=request.limit or request.top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return SearchResponse(
        project_slug=request.project_slug,
        query=request.query,
        results=results,
    )


@app.post("/demo/load-sample")
def load_demo_sample() -> dict[str, str]:
    load_sample_data(get_settings())
    return {"status": "loaded"}

# Architecture

## Overview

```text
Google Drive
  -> Google Drive OAuth client
  -> Drive sync/indexer
  -> Extractors
  -> Chunking
  -> Embeddings
  -> ChromaDB vector database
  -> Retriever and answer engine
  -> FastAPI API
  -> MCP JSON-RPC endpoint
  -> ChatGPT connector
```

The backend is project-based. Each project stores a Drive folder ID, source metadata,
embedding profile information, and indexed chunks. Retrieval always filters by
`project_id`, so multiple research projects can share one local backend without mixing
source material.

## Components

### FastAPI

`app/main.py` exposes health, project, Drive indexing, search, ask, index-status, and MCP
routes. It keeps API contracts small and delegates work to service modules.

### SQLite Metadata

SQLite stores projects, sources, source status, Drive metadata, timestamps, and embedding
profile IDs. This gives the vector index enough context to return citations and detect
embedding-profile mismatches.

### Google Drive

The Drive layer uses readonly OAuth. It can:

- list files in a folder
- recursively preview folder contents
- export Google Docs as plain text
- download supported binary files for extraction

Future production work should add webhook/push notification support and stronger
incremental sync.

### Extractors

Extractors convert local files into text units with metadata:

- TXT: plain text
- Google Docs: exported plain text
- PDF: text per page when available
- DOCX: paragraphs and tables
- Images: OCR through Tesseract or optional OpenAI vision

If OCR is unavailable, files are reported as pending OCR instead of failing the indexing
run.

### Chunking

The chunker creates overlapping text chunks and preserves source metadata such as title,
source type, Drive URL, and page number. Each chunk receives a stable chunk ID.

### Embeddings

The embedding provider supports:

- OpenAI embeddings when `OPENAI_API_KEY` is configured
- deterministic mock embeddings for local tests and demos without secrets

Embedding profiles are recorded so stale vectors are detected instead of causing runtime
dimension errors.

### Vector Store

ChromaDB stores chunk vectors under `.data/chroma` locally. Collections are scoped by
project and embedding profile so retrieval remains isolated.

### Retriever and Answer Engine

The retriever returns:

- answer context
- matching chunks
- citations

The answer engine builds structured research outputs for facts, conflicts, quotes,
timelines, and research briefs. In mock mode it is deterministic; in OpenAI mode it sends
only retrieved context to the model.

### MCP Endpoint

`POST /mcp` implements an HTTP JSON-RPC MCP-compatible subset:

- `initialize`
- `tools/list`
- `tools/call`

MCP tools call the same services as the REST API. Tool responses use object-shaped
`structuredContent` for ChatGPT compatibility and return clean JSON errors instead of
tracebacks.

## Data Flow

1. User creates a project with a Drive folder ID.
2. Drive indexer lists and downloads/exports supported files.
3. Extractors produce text with source metadata.
4. Chunker creates overlapping chunks.
5. Embedding provider embeds each chunk.
6. ChromaDB stores vectors; SQLite stores source metadata.
7. `/search`, `/ask`, or MCP tools retrieve project-scoped evidence.
8. Responses include citations and Drive source links.

## ChatGPT Connector Flow

1. Run the FastAPI app locally.
2. Expose it with ngrok for a demo.
3. Register the `/mcp` URL as a ChatGPT connector.
4. ChatGPT discovers tools through `tools/list`.
5. ChatGPT calls tools through `tools/call`.
6. The backend returns structured research answers, citations, and source links.

## Production Considerations

- Replace local ngrok demos with a hosted HTTPS deployment.
- Require MCP API key or stronger connector auth.
- Add background indexing and retry queues.
- Add Drive change detection and cleanup of deleted files.
- Add observability around indexing, retrieval, OCR, and API errors.

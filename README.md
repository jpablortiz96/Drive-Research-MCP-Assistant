# Drive Research MCP Assistant

Reusable AI research assistant that indexes Google Drive folders and exposes
source-cited research tools to ChatGPT through MCP.

## What It Does

Drive Research MCP Assistant is a local MVP backend for research projects where Google
Drive is the source of truth. It indexes documents into SQLite and ChromaDB, retrieves
relevant evidence, returns citations/source links, and exposes the same research tools
through a ChatGPT-compatible MCP endpoint.

GitHub description suggestion:

> Reusable AI research assistant that indexes Google Drive folders and exposes
> source-cited research tools to ChatGPT through MCP.

## What It Is Not

- Not a custom chatbot UI.
- Not a hosted multi-tenant SaaS.
- Not a replacement for Google Drive permissions or production authentication.
- Not a full OCR review workflow for scanned archives.

## Core Features

- Multi-project support, with each project mapped to a Drive folder.
- Google Drive readonly OAuth for listing, exporting, and downloading files.
- TXT, Google Docs, PDF, DOCX, and image/OCR extraction.
- Chunking, embeddings, and persistent ChromaDB vector search.
- SQLite metadata for projects, sources, and embedding profiles.
- `/search` for raw retrieval and `/ask` for cited research answers.
- MCP JSON-RPC endpoint for ChatGPT connector demos.
- Deterministic mock embeddings/answers when API keys are not configured.
- Pytest and Ruff coverage suitable for CI without real credentials.

## Architecture Overview

```text
Google Drive
  -> Drive client and sync
  -> File extractors
  -> Chunker
  -> Embedding provider
  -> ChromaDB vector store
  -> Retriever / answer engine
  -> FastAPI endpoints
  -> MCP JSON-RPC endpoint
  -> ChatGPT connector
```

## Supported File Types

- `text/plain`
- Google Docs exported as plain text
- `application/pdf` with page-level citations when text is extractable
- DOCX files with paragraphs and tables
- PNG, JPG, JPEG, and WEBP images through OCR

OCR uses local Tesseract when available. If OCR is unavailable, the index report marks
the file as pending OCR instead of crashing. Optional OpenAI vision OCR can be enabled
with `OCR_VISION_MODE=openai` and `OPENAI_API_KEY`.

## Quickstart

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

## Google Drive OAuth Setup

1. Create a Google Cloud OAuth desktop client.
2. Download the OAuth client file as `credentials.json`.
3. Keep `credentials.json` in the project root locally.
4. Run:

```powershell
python -m app.drive.auth_cli
```

Check auth:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/drive/auth/status
```

The default Drive scope is readonly:

```text
https://www.googleapis.com/auth/drive.readonly
```

Never commit `.env`, `credentials.json`, or `token.json`.

## Environment Variables

Use `.env.example` as the template. Keep real values only in `.env`.

Important variables:

- `OPENAI_API_KEY`: optional; enables OpenAI embeddings/answers.
- `EMBEDDING_PROVIDER`: `auto`, `mock`, or `openai`.
- `ANSWER_ENGINE_MODE`: `auto`, `mock`, or `openai`.
- `GOOGLE_CREDENTIALS_PATH`: local OAuth client file path.
- `GOOGLE_TOKEN_PATH`: local OAuth token file path.
- `DRIVE_DOWNLOAD_DIR`: local temporary Drive download folder.
- `MCP_REQUIRE_API_KEY`: enable for non-local MCP demos.
- `MCP_API_KEY`: shared demo key when MCP API key protection is enabled.

## Local API Examples

Create a project:

```powershell
$body = @{
  name = "Demo Research Project"
  description = "Local Drive-backed research demo"
  drive_folder_id = "YOUR_GOOGLE_DRIVE_FOLDER_ID"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/projects" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

Index a Drive folder:

```powershell
$body = @{
  recursive = $true
  force_reindex = $false
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/projects/1/drive-index" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Search sources:

```powershell
$body = @{
  query = "What evidence mentions the event date?"
  top_k = 5
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/projects/1/search" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Ask for a cited research answer:

```powershell
$body = @{
  question = "Find conflicting accounts about the event date and cite the sources"
  answer_style = "conflicts"
  top_k = 8
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/projects/1/ask" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Useful answer styles:

- `research_brief`
- `facts`
- `conflicts`
- `quotes`
- `timeline`
- `source_strength`

## MCP / ChatGPT Connector

The app exposes an MCP-compatible HTTP JSON-RPC endpoint:

- `GET /mcp/status`
- `POST /mcp`
- `OPTIONS /mcp`

Implemented JSON-RPC methods:

- `initialize`
- `tools/list`
- `tools/call`

Run locally:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check MCP status:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/mcp/status | ConvertTo-Json -Depth 10
```

Run the smoke test:

```powershell
python scripts/mcp_smoke.py --base-url http://127.0.0.1:8000 --project-id 1
```

Expose the local server for a ChatGPT connector demo:

```powershell
ngrok http 8000
```

Use the generated URL:

```text
https://YOUR-NGROK-SUBDOMAIN.ngrok.app/mcp
```

Approximate ChatGPT setup:

1. Open ChatGPT settings.
2. Go to Apps & Connectors.
3. Enable Developer mode or Advanced settings if available.
4. Create a connector.
5. Paste the `/mcp` URL.
6. Save and test the tools.

The exact menu depends on account and connector access.

## Security Notes

- Do not commit `.env`, `credentials.json`, `token.json`, or local database/vector data.
- Use the readonly Google Drive scope unless write access is explicitly required.
- Enable `MCP_REQUIRE_API_KEY=true` for non-local demos.
- Treat ngrok URLs as temporary public URLs, not production authentication.
- See `SECURITY.md` for more detail.

## Tests and Lint

```powershell
python -m pytest
python -m ruff check .
```

Tests use mocks and do not require real Google credentials or OpenAI keys.

## Current MVP Limitations

- Local answer mode is deterministic and extractive.
- OCR quality depends on Tesseract or optional OpenAI vision.
- Indexing is synchronous and intended for local demos.
- Drive change detection is basic; production sync/webhooks are future work.
- MCP API key protection is suitable for demos, not full production auth.

## Roadmap

- Background indexing jobs.
- Drive change detection and cleanup.
- Scanned PDF/OCR review queue.
- Hosted deployment profile.
- Stronger connector authentication.
- Admin tools for multi-project operations.

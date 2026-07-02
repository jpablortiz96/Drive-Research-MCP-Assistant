# Security

## Secrets and Local Files

Never commit:

- `.env`
- `credentials.json`
- `token.json`
- `google_token.json`
- local SQLite databases
- local ChromaDB data
- downloaded Drive files

Use `.env.example` for safe placeholders only.

## Google Drive OAuth

The MVP is designed for readonly Google Drive access:

```text
https://www.googleapis.com/auth/drive.readonly
```

Keep OAuth credentials and tokens local. Rotate credentials if they are accidentally
shared.

## MCP Access

For local demos, `MCP_REQUIRE_API_KEY=false` is convenient. For any non-local or shared
demo, set:

```env
MCP_REQUIRE_API_KEY=true
MCP_API_KEY=replace-with-a-random-demo-key
```

Callers must then send:

```text
X-MCP-API-Key: replace-with-a-random-demo-key
```

## Ngrok

Ngrok URLs are temporary public URLs. They are useful for demos, but they are not
production authentication. Stop ngrok when the demo is finished and rotate any demo API
key that was shared.

## Reporting Issues

If this repository is used for client work, report security issues privately to the
repository owner instead of opening public issues with credentials, tokens, Drive URLs,
or private research content.

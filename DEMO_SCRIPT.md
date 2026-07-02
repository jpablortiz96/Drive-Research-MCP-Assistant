# 2-Minute Demo Script

## 0:00 - Show the Drive Folder

"This Google Drive folder is the source of truth for the research project. It can
contain TXT files, Google Docs, PDFs, DOCX documents, scanned/OCR documents, and images."

Show a folder with a mix of files:

- interview transcript or notes
- PDF/book excerpt
- DOCX research document
- image or scanned document

## 0:20 - Confirm the Local Backend

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/drive/auth/status
```

"The backend uses readonly Google Drive OAuth. Credentials and tokens stay local and are
not committed."

## 0:35 - Index or Reindex the Drive Folder

```powershell
$body = @{
  recursive = $true
  force_reindex = $true
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/projects/1/drive-index" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

"The report shows indexed files, pending OCR files, unsupported files, and errors. PDF
pages keep page numbers for citations. If OCR is not available, scanned files are marked
pending instead of breaking the run."

## 0:55 - Show MCP Status

```powershell
Invoke-RestMethod http://127.0.0.1:8000/mcp/status | ConvertTo-Json -Depth 10
```

"The same backend exposes MCP tools for ChatGPT. This is the intended interface; there is
no custom chatbot UI."

## 1:10 - Expose the MCP Endpoint

```powershell
ngrok http 8000
```

"For a local demo, ngrok gives ChatGPT a temporary HTTPS URL."

Use:

```text
https://YOUR-NGROK-SUBDOMAIN.ngrok.app/mcp
```

## 1:25 - Connect ChatGPT

"In ChatGPT, open Apps & Connectors, enable developer connector settings if available,
create a connector, and paste the `/mcp` URL. The exact menu depends on account access."

## 1:40 - Ask Research Questions in ChatGPT

Ask:

```text
Find conflicting accounts about the event date and cite the sources.
```

Then ask:

```text
Find documentary-quality quotes about the event.
```

Then ask:

```text
What evidence comes from PDFs or OCR documents?
```

"The response includes source-cited findings, conflicts, quotes, Drive links, and page
numbers when available."

## 2:00 - Close

"To reuse this for a different research project, create another project with a different
Drive folder ID and run the same index command. The architecture stays the same."

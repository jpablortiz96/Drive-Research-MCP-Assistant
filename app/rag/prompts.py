from app.schemas import AskRequest, Citation, SearchHit

SYSTEM_PROMPT = """You are a research assistant.
Use only the provided context.
Cite every non-obvious claim.
Surface conflicts clearly.
Prefer strongest primary sources.
Do not invent sources.
If evidence is insufficient, say so.
Keep the answer concise but useful.
Return structured JSON matching the requested schema."""


def build_answer_prompt(
    *,
    request: AskRequest,
    chunks: list[SearchHit],
    citations: list[Citation],
) -> str:
    context = "\n\n".join(
        f"[{chunk.citation}]\nTitle: {chunk.source_title}\nText: {chunk.text}"
        for chunk in chunks
    )
    citation_context = "\n".join(
        f"- {citation.title}: {citation.drive_url or 'no link'}"
        for citation in citations
    )
    return f"""Question: {request.question}
Answer style: {request.answer_style}

Context:
{context}

Available source links:
{citation_context}

Return JSON with:
project_id, question, answer_style, answer, key_findings, conflicts,
documentary_quotes, citations, source_links, retrieval_debug."""


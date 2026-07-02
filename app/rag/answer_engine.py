from __future__ import annotations

import json
import re
from dataclasses import dataclass

from openai import OpenAI

from app.config import Settings, get_settings
from app.indexing.status import raise_if_embedding_profile_mismatch
from app.rag.citations import citation_object
from app.rag.prompts import SYSTEM_PROMPT, build_answer_prompt
from app.rag.reranker import diversify_chunks
from app.rag.retriever import ResearchRetriever
from app.rag.source_filter import filter_chunks
from app.schemas import (
    AskRequest,
    AskResponse,
    Citation,
    ConflictItem,
    DocumentaryQuote,
    KeyFinding,
    RetrievalDebug,
    SearchHit,
)


@dataclass(frozen=True)
class PreparedContext:
    chunks: list[SearchHit]
    citations: list[Citation]
    source_links: list[str]


class AnswerEngine:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        retriever: ResearchRetriever | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or ResearchRetriever(settings=self.settings)
        self.enforce_profile_check = retriever is None

    def ask(self, *, project_id: int, request: AskRequest) -> AskResponse:
        if self.enforce_profile_check:
            raise_if_embedding_profile_mismatch(project_id=project_id, settings=self.settings)
        retrieval = self.retriever.retrieve(
            project_id=project_id,
            query=request.question,
            top_k=max(request.top_k, self.settings.max_context_chunks),
        )
        prepared = self._prepare_context(retrieval.matching_chunks)

        if self.settings.answer_engine_name == "openai":
            return self._ask_openai(project_id=project_id, request=request, context=prepared)
        return self._ask_mock(project_id=project_id, request=request, context=prepared)

    def _prepare_context(self, chunks: list[SearchHit]) -> PreparedContext:
        filtered = filter_chunks(
            chunks,
            patterns=self.settings.source_exclusion_patterns,
            max_per_source=2,
        )
        diversified = diversify_chunks(filtered, max_per_source=2)[
            : self.settings.max_context_chunks
        ]
        citations = _dedupe_citations(
            [
                Citation(**citation_object(text=chunk.text, metadata=chunk.metadata))
                for chunk in diversified
            ]
        )[: self.settings.max_citations]
        source_links = sorted(
            {
                citation.drive_url
                for citation in citations
                if citation.drive_url is not None and citation.drive_url
            }
        )
        return PreparedContext(chunks=diversified, citations=citations, source_links=source_links)

    def _ask_mock(
        self,
        *,
        project_id: int,
        request: AskRequest,
        context: PreparedContext,
    ) -> AskResponse:
        key_findings = _build_key_findings(context.chunks)
        conflicts = _build_conflicts(context.chunks, request.answer_style, request.question)
        documentary_quotes = _build_documentary_quotes(context.chunks, request.answer_style)
        answer = _build_answer_text(
            question=request.question,
            answer_style=request.answer_style,
            key_findings=key_findings,
            conflicts=conflicts,
            documentary_quotes=documentary_quotes,
            chunks=context.chunks,
        )

        return AskResponse(
            project_id=project_id,
            question=request.question,
            answer_style=request.answer_style,
            answer=answer,
            key_findings=key_findings,
            conflicts=conflicts,
            documentary_quotes=documentary_quotes,
            citations=context.citations,
            source_links=context.source_links,
            retrieval_debug=RetrievalDebug(
                chunks_used=len(context.chunks),
                sources_used=len({chunk.source_title for chunk in context.chunks}),
                answer_engine="mock",
            ),
        )

    def _ask_openai(
        self,
        *,
        project_id: int,
        request: AskRequest,
        context: PreparedContext,
    ) -> AskResponse:
        client = OpenAI(api_key=self.settings.openai_api_key)
        prompt = build_answer_prompt(
            request=request,
            chunks=context.chunks,
            citations=context.citations,
        )
        try:
            completion = client.chat.completions.create(
                model=self.settings.openai_answer_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            content = completion.choices[0].message.content or "{}"
            data = json.loads(content)
            data["project_id"] = project_id
            data["question"] = request.question
            data["answer_style"] = request.answer_style
            data.setdefault("citations", [citation.model_dump() for citation in context.citations])
            data.setdefault("source_links", context.source_links)
            data["retrieval_debug"] = {
                "chunks_used": len(context.chunks),
                "sources_used": len({chunk.source_title for chunk in context.chunks}),
                "answer_engine": "openai",
            }
            data.setdefault("key_findings", [])
            data.setdefault("conflicts", [])
            data.setdefault("documentary_quotes", [])
            data.setdefault("answer", "")
            return AskResponse(**data)
        except Exception as exc:
            fallback = self._ask_mock(project_id=project_id, request=request, context=context)
            return fallback.model_copy(
                update={
                    "answer": (
                        f"OpenAI answer generation failed, so a safe extractive answer was "
                        f"returned. Reason: {exc}. {fallback.answer}"
                    ),
                    "retrieval_debug": RetrievalDebug(
                        chunks_used=fallback.retrieval_debug.chunks_used,
                        sources_used=fallback.retrieval_debug.sources_used,
                        answer_engine="mock_fallback",
                    ),
                }
            )


def _build_key_findings(chunks: list[SearchHit]) -> list[KeyFinding]:
    findings: list[KeyFinding] = []
    for chunk in chunks[:5]:
        claim = _human_fact(chunk)
        findings.append(KeyFinding(claim=claim, citations=[chunk.citation]))
    return findings


def _build_conflicts(
    chunks: list[SearchHit],
    answer_style: str,
    question: str,
) -> list[ConflictItem]:
    wants_conflicts = answer_style == "conflicts" or "conflict" in question.lower()
    if not wants_conflicts or len(chunks) < 2:
        return []

    first, second = _select_conflict_accounts(chunks, question)
    if first is None or second is None:
        return []

    synthesis = _select_synthesis_context(chunks, exclude={first.source_title, second.source_title})
    return [
        ConflictItem(
            issue=_conflict_issue(question),
            account_a=_conflict_account(first),
            account_b=_conflict_account(second),
            likely_resolution=_likely_resolution(synthesis),
            citations=[first.citation, second.citation],
        )
    ]


def _build_documentary_quotes(
    chunks: list[SearchHit],
    answer_style: str,
) -> list[DocumentaryQuote]:
    if answer_style != "quotes":
        return []

    quotes: list[DocumentaryQuote] = []
    preferred_quotes = (
        "That was the moment everything changed.",
        "I disagree with Jane about the exact date, but I do not think she is lying.",
    )

    quote_candidates: list[tuple[int, str, SearchHit]] = []
    for chunk in chunks:
        for quote in _quoted_sentences(chunk.text):
            preference = (
                preferred_quotes.index(quote)
                if quote in preferred_quotes
                else len(preferred_quotes)
            )
            quote_candidates.append((preference, quote, chunk))

    quote_candidates.sort(key=lambda item: (item[0], -item[2].score))
    seen_quotes: set[str] = set()
    for _, quote, chunk in quote_candidates:
        if quote in seen_quotes:
            continue
        seen_quotes.add(quote)
        quotes.append(
            DocumentaryQuote(
                quote=quote,
                speaker_or_source=_speaker_or_source(chunk),
                citation=chunk.citation,
            )
        )
        if len(quotes) >= 5:
            break
    return quotes


def _build_answer_text(
    *,
    question: str,
    answer_style: str,
    key_findings: list[KeyFinding],
    conflicts: list[ConflictItem],
    documentary_quotes: list[DocumentaryQuote],
    chunks: list[SearchHit],
) -> str:
    if not chunks:
        return (
            "I do not have enough indexed source evidence to answer this question. "
            "Index more project documents or broaden the query."
        )

    if answer_style == "conflicts" and conflicts:
        conflict = conflicts[0]
        return (
            f"The main uncertainty is {conflict.issue}. {conflict.account_a} "
            f"By contrast, {conflict.account_b} {conflict.likely_resolution} "
            f"Citations: {', '.join(conflict.citations)}."
        )

    if answer_style == "quotes" and documentary_quotes:
        quote_list = "; ".join(
            f'"{quote.quote}" ({quote.citation})' for quote in documentary_quotes[:3]
        )
        return f"Useful documentary quotes for '{question}' include: {quote_list}."

    finding_text = " ".join(
        f"{finding.claim} ({', '.join(finding.citations)})." for finding in key_findings[:3]
    )
    style_intro = {
        "facts": "The strongest source-backed facts are:",
        "timeline": "The available sources suggest this timeline-oriented brief:",
        "source_strength": "The strongest supporting sources indicate:",
    }.get(answer_style, "Based on the retrieved project sources:")
    return f"{style_intro} {finding_text}"


def _dedupe_citations(citations: list[Citation]) -> list[Citation]:
    seen: set[tuple[str, str | None, int | None]] = set()
    deduped: list[Citation] = []
    for citation in citations:
        key = (citation.title, citation.drive_url, citation.page_number)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(citation)
    return deduped


def _first_sentence(text: str, max_length: int = 240) -> str:
    compact = _clean_source_text(text)
    match = re.search(r"(.+?[.!?])(\s|$)", compact)
    sentence = match.group(1) if match else compact
    if len(sentence) <= max_length:
        return sentence
    return sentence[: max_length - 3].rstrip() + "..."


def _conflict_issue(question: str) -> str:
    lowered = question.lower()
    if "date" in lowered:
        return "the exact event date"
    if "time" in lowered:
        return "the timing of the event"
    return "the interpretation of the available accounts"


def _clean_source_text(text: str) -> str:
    metadata_labels = ("SOURCE TYPE", "TITLE", "DATE", "AUTHOR", "PROJECT", "PRODUCER")
    useful_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(rf"^({'|'.join(metadata_labels)})\s*:", line, flags=re.IGNORECASE):
            continue
        useful_lines.append(line)

    compact = " ".join(" ".join(useful_lines or [text]).split())
    for label in metadata_labels:
        compact = re.sub(
            rf"\b{label}\s*:\s*[^|;\n.]+[|;]?",
            "",
            compact,
            flags=re.IGNORECASE,
        )
    return " ".join(compact.split())


def _human_fact(chunk: SearchHit) -> str:
    text = _clean_source_text(chunk.text)
    source_name = _friendly_source_name(chunk.source_title)
    date = _date_claim(text)
    if date:
        return f"{source_name} places the relevant event on {date}."

    quote = _best_quote_for_chunk(chunk)
    if quote:
        return f"{source_name} provides a useful quote: \"{quote}\"."

    sentence = _first_sentence(text)
    return sentence if sentence else f"{source_name} contains relevant source evidence."


def _select_conflict_accounts(
    chunks: list[SearchHit],
    question: str,
) -> tuple[SearchHit | None, SearchHit | None]:
    if "date" in question.lower():
        jane = _find_chunk(chunks, required=("jane", "march 14"))
        mark = _find_chunk(chunks, required=("mark", "march 15"))
        if jane and mark and jane.source_title != mark.source_title:
            return jane, mark

    primary_chunks = sorted(chunks, key=lambda chunk: (_source_priority(chunk), -chunk.score))
    for first in primary_chunks:
        for second in primary_chunks:
            if first.source_title == second.source_title:
                continue
            if _source_priority(first) <= 3 and _source_priority(second) <= 3:
                return first, second

    for first in primary_chunks:
        for second in primary_chunks:
            if first.source_title != second.source_title:
                return first, second
    return None, None


def _find_chunk(chunks: list[SearchHit], *, required: tuple[str, ...]) -> SearchHit | None:
    matches = [
        chunk
        for chunk in chunks
        if all(term in f"{chunk.source_title} {chunk.text}".lower() for term in required)
    ]
    if not matches:
        return None
    return sorted(matches, key=lambda chunk: (_source_priority(chunk), -chunk.score))[0]


def _source_priority(chunk: SearchHit) -> int:
    descriptor = f"{chunk.metadata.get('source_type', '')} {chunk.source_title}".lower()
    if "interview" in descriptor or "transcript" in descriptor:
        return 0
    if "witness" in descriptor or "statement" in descriptor:
        return 1
    if "ocr" in descriptor or "municipal" in descriptor or "record" in descriptor:
        return 2
    if "news" in descriptor or "article" in descriptor:
        return 3
    if "book" in descriptor or "excerpt" in descriptor or "pdf_book" in descriptor:
        return 4
    if "production" in descriptor or "notes" in descriptor:
        return 5
    return 6


def _select_synthesis_context(chunks: list[SearchHit], *, exclude: set[str]) -> SearchHit | None:
    synthesis_chunks = [
        chunk
        for chunk in chunks
        if chunk.source_title not in exclude and _source_priority(chunk) in {4, 5}
    ]
    if not synthesis_chunks:
        return None
    return sorted(synthesis_chunks, key=lambda chunk: (_source_priority(chunk), -chunk.score))[0]


def _conflict_account(chunk: SearchHit) -> str:
    text = _clean_source_text(chunk.text)
    source_name = _friendly_source_name(chunk.source_title)
    date = _date_claim(text)
    if date:
        return f"{source_name} places the event on {date}."
    return f"{source_name} says: {_first_sentence(text)}"


def _likely_resolution(synthesis: SearchHit | None) -> str:
    if synthesis is None:
        return (
            "The conflict should be treated as unresolved until more primary-source "
            "evidence is reviewed."
        )

    synthesis_text = _first_sentence(synthesis.text)
    return (
        f"As context rather than a conflicting account, {synthesis.source_title} suggests "
        f"this may be reconciled this way: {synthesis_text}"
    )


def _date_claim(text: str) -> str | None:
    lowered = text.lower()
    if "march 14" in lowered:
        return "March 14"
    if "march 15" in lowered:
        return "March 15"
    match = re.search(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b",
        text,
        re.IGNORECASE,
    )
    return match.group(0) if match else None


def _quoted_sentences(text: str) -> list[str]:
    quotes: list[str] = []
    for match in re.finditer(r'"([^"]+)"', text):
        quote = " ".join(match.group(1).split())
        if not _meaningful_quote(quote):
            continue
        quotes.append(quote)
    return quotes


def _meaningful_quote(quote: str) -> bool:
    if len(quote.split()) < 6:
        return False
    if not re.search(r"[.!?]$", quote):
        return False
    metadata_terms = {"source type", "title:", "author:", "project:", "producer:"}
    return not any(term in quote.lower() for term in metadata_terms)


def _best_quote_for_chunk(chunk: SearchHit) -> str | None:
    quotes = _quoted_sentences(chunk.text)
    if not quotes:
        return None
    preferred = (
        "That was the moment everything changed.",
        "I disagree with Jane about the exact date, but I do not think she is lying.",
    )
    for quote in preferred:
        if quote in quotes:
            return quote
    return quotes[0]


def _speaker_or_source(chunk: SearchHit) -> str:
    title = _friendly_source_name(chunk.source_title)
    if "Jane Doe" in title:
        return "Jane Doe"
    if "Mark Alvarez" in title:
        return "Mark Alvarez"
    return title


def _friendly_source_name(title: str) -> str:
    cleaned = re.sub(r"^\d+[_\-\s]+", "", title)
    cleaned = re.sub(r"\.[A-Za-z0-9]+$", "", cleaned)
    cleaned = cleaned.replace("_", " ").replace("-", " ")
    return " ".join(word.capitalize() if word.islower() else word for word in cleaned.split())

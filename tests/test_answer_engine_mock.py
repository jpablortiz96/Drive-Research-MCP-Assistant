from app.config import Settings
from app.rag.answer_engine import AnswerEngine
from app.schemas import AskRequest, Citation, RetrievalResponse, SearchHit


class FakeRetriever:
    def retrieve(self, *, project_id: int, query: str, top_k: int) -> RetrievalResponse:
        chunks = [
            make_hit(
                title="01_interview_jane_doe.txt",
                text=(
                    "TITLE: Jane interview\n"
                    "Jane Doe places the event on March 14 before midnight. "
                    '"That was the moment everything changed."'
                ),
                score=0.95,
                source_id=1,
                source_type="interview_transcript",
            ),
            make_hit(
                title="01_interview_jane_doe.txt",
                text="Jane Doe repeats that the warehouse activity began late on March 14.",
                score=0.93,
                source_id=1,
                source_type="interview_transcript",
            ),
            make_hit(
                title="02_interview_mark_alvarez.txt",
                text=(
                    "Mark Alvarez says he saw the vans after midnight on March 15. "
                    '"I disagree with Jane about the exact date, but I do not think she is lying."'
                ),
                score=0.92,
                source_id=2,
                source_type="interview_transcript",
            ),
            make_hit(
                title="03_book_excerpt.pdf",
                text=(
                    "The book excerpt says both accounts may be compatible if the event "
                    "crossed midnight."
                ),
                score=0.70,
                source_id=3,
                source_type="pdf_book_excerpt",
            ),
            make_hit(
                title="04_production_notes.txt",
                text='TITLE: Notes "Riverside" PROJECT: Demo. Producers should compare dates.',
                score=0.60,
                source_id=4,
                source_type="production_notes",
            ),
        ]
        return RetrievalResponse(
            project_id=project_id,
            query=query,
            answer_context="\n\n".join(chunk.text for chunk in chunks),
            matching_chunks=chunks,
            citations=[
                Citation(
                    title=chunk.source_title,
                    source_type="text_file",
                    drive_url=f"https://drive.google.com/file/d/{chunk.source_id}/view",
                    excerpt=chunk.text[:100],
                )
                for chunk in chunks
            ],
        )


def make_hit(
    title: str,
    text: str,
    score: float,
    source_id: int,
    source_type: str,
) -> SearchHit:
    return SearchHit(
        chunk_id=f"source-{source_id}:chunk-0",
        text=text,
        score=score,
        citation=f"{title}#chunk-0",
        source_id=source_id,
        source_title=title,
        chunk_index=0,
        metadata={
            "chunk_id": f"source-{source_id}:chunk-0",
            "source_id": source_id,
            "source_title": title,
            "source_type": source_type,
            "drive_url": f"https://drive.google.com/file/d/{source_id}/view",
            "chunk_index": 0,
        },
    )


def test_answer_engine_returns_citations_and_conflicts_without_openai(tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        answer_engine_mode="mock",
        auto_load_sample_data=False,
    )
    engine = AnswerEngine(settings=settings, retriever=FakeRetriever())

    response = engine.ask(
        project_id=4,
        request=AskRequest(
            question="Find conflicting accounts about the event date and cite the sources",
            answer_style="conflicts",
            top_k=8,
        ),
    )

    assert response.retrieval_debug.answer_engine == "mock"
    assert response.citations
    assert response.conflicts
    conflict = response.conflicts[0]
    assert "Jane Doe" in conflict.account_a
    assert "March 14" in conflict.account_a
    assert "Mark Alvarez" in conflict.account_b
    assert "March 15" in conflict.account_b
    assert len(set(conflict.citations)) == 2
    assert "book excerpt" in conflict.likely_resolution.lower()


def test_answer_engine_quotes_style_returns_documentary_quotes(tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        answer_engine_mode="mock",
        auto_load_sample_data=False,
    )
    engine = AnswerEngine(settings=settings, retriever=FakeRetriever())

    response = engine.ask(
        project_id=4,
        request=AskRequest(
            question="What quotes would work well in a documentary?",
            answer_style="quotes",
            top_k=8,
        ),
    )

    assert response.documentary_quotes
    assert response.documentary_quotes[0].quote == "That was the moment everything changed."
    assert (
        response.documentary_quotes[1].quote
        == "I disagree with Jane about the exact date, but I do not think she is lying."
    )
    assert response.citations


def test_answer_engine_facts_style_cleans_metadata_prefixes(tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "app.sqlite3",
        chroma_path=tmp_path / "chroma",
        openai_api_key=None,
        answer_engine_mode="mock",
        auto_load_sample_data=False,
    )
    engine = AnswerEngine(settings=settings, retriever=FakeRetriever())

    response = engine.ask(
        project_id=4,
        request=AskRequest(
            question="Give me the five most interesting facts about this person.",
            answer_style="facts",
            top_k=8,
        ),
    )

    assert response.key_findings
    claims = " ".join(finding.claim for finding in response.key_findings)
    assert "TITLE:" not in claims
    assert "PROJECT:" not in claims
    assert "Jane Doe places the relevant event on March 14." in claims
    assert all(finding.citations for finding in response.key_findings)

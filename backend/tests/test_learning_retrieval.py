import json
import re
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import ai
from app.api.ai import LearningChatRequest
from app.models.entities import ProcessingStatus
from app.services.learning_retrieval import (
    EvidenceDocument,
    chunk_document_text,
    document_page_count,
    retrieve_evidence,
    retrieve_evidence_across_documents,
    select_page_range,
    _tokens,
)

def _classified_newspaper_structure(ocr_text: str) -> str:
    markers = list(re.finditer(r"(?m)^--- Page (\d+) ---\s*$", ocr_text or ""))
    articles = []
    if markers:
        for index, marker in enumerate(markers):
            start = marker.end()
            end = markers[index + 1].start() if index + 1 < len(markers) else len(ocr_text)
            text = ocr_text[start:end].strip()
            if text:
                articles.append({"page": int(marker.group(1)), "headline": None, "text": text})
    elif (ocr_text or "").strip():
        articles.append({"page": 1, "headline": None, "text": ocr_text.strip()})
    return json.dumps({
        "newspaper": {
            "version": "newspaper-classifier-v1",
            "articles": articles,
        }
    })



def test_document_chunking_retains_pdf_page_numbers_and_paragraphs():
    source = (
        "--- Page 1 ---\n"
        "The Kolkata Municipal Corporation approved a new water project.\n\n"
        "The project will serve 42 neighbourhoods.\n"
        "--- Page 2 ---\n"
        "Construction is expected to begin in April 2027."
    )

    chunks = chunk_document_text(source, max_chars=80)

    assert chunks
    assert chunks[0][0] == 1
    assert any(page == 1 and "42 neighbourhoods" in text for page, text in chunks)
    assert any(page == 2 and "April 2027" in text for page, text in chunks)


def test_bm25_retrieval_finds_the_relevant_learning_passage():
    source = (
        "--- Page 1 ---\n"
        "The Kolkata Municipal Corporation approved a new water project for the eastern wards. "
        "The project will serve 42 neighbourhoods and construction will begin in April 2027.\n\n"
        "A separate report said the local football club won its match on Sunday."
    )

    evidence = retrieve_evidence(source, "When will the Kolkata water project begin?", limit=3)

    assert evidence
    assert evidence[0].page_number == 1
    assert "April 2027" in evidence[0].text
    assert "football club" not in evidence[0].text


def test_bm25_retrieval_returns_no_evidence_for_unmatched_query():
    source = "The district announced a new public hospital in the northern block."
    assert retrieve_evidence(source, "What was the cricket score in the final?") == []


def test_math_tokenization_preserves_single_letter_variables_and_constants():
    tokens = _tokens("Let x = 2 and y = 3; A v = λv, where n = 1.")
    assert {"x", "y", "2", "3", "a", "v", "λ", "n", "1"}.issubset(set(tokens))
    assert "and" not in tokens
    assert "where" not in tokens


def test_math_retrieval_matches_variable_names_and_numeric_constants():
    source = (
        "--- Page 1 ---\n"
        "Let x = 2. The function is y = 2x + 1.\n"
        "--- Page 2 ---\n"
        "A graph has vertices and edges."
    )
    evidence = retrieve_evidence(source, "For x = 2, what is y?", limit=2)
    assert evidence
    assert evidence[0].page_number == 1
    assert "y = 2x + 1" in evidence[0].text


def test_unicode_tokenization_retrieves_bengali_passages():
    source = "কলকাতায় নতুন জল প্রকল্পের অনুমোদন দিয়েছে পুরসভা।"
    evidence = retrieve_evidence(source, "কলকাতায় জল প্রকল্প")

    assert evidence
    assert "জল প্রকল্প" in evidence[0].text


def test_page_range_selection_keeps_only_requested_pdf_pages():
    source = "--- Page 1 ---\nFirst page facts.\n--- Page 2 ---\nSecond page facts.\n--- Page 3 ---\nThird page facts."

    selected = select_page_range(source, 2, 2)

    assert document_page_count(source) == 3
    assert "Second page facts" in selected
    assert "First page facts" not in selected
    assert "Third page facts" not in selected


def test_cross_document_retrieval_keeps_document_and_page_citations():
    documents = [
        EvidenceDocument("doc-a", "council.pdf", "--- Page 1 ---\nThe council approved a river project."),
        EvidenceDocument("doc-b", "follow-up.pdf", "--- Page 2 ---\nThe river project will begin in April 2027."),
    ]

    evidence = retrieve_evidence_across_documents(documents, "When does the river project begin?", limit=4)

    assert {item.document_id for item in evidence} == {"doc-a", "doc-b"}
    assert {item.document_name for item in evidence} == {"council.pdf", "follow-up.pdf"}
    assert {item.page_number for item in evidence} == {1, 2}


@pytest.mark.asyncio
async def test_learning_chat_is_document_scoped_and_returns_cited_source_passages(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        original_filename="municipal-update.pdf",
        source_language="en",
        language_confidence=None,
        ocr_text=(
            "--- Page 1 ---\n"
            "The Kolkata Municipal Corporation approved a new water project. "
            "The project will serve 42 neighbourhoods and construction will begin in April 2027."
        ),
    )
    article_text = document.ocr_text.split("\n", 1)[1]
    document.ocr_text += "\nBUY NOW: call 9876543210 for a special offer."
    document.ocr_structured = json.dumps({
        "newspaper": {
            "version": "newspaper-classifier-v1",
            "articles": [{"page": 1, "headline": None, "text": article_text}],
            "advertisements": [{"page": 1, "text": "BUY NOW: call 9876543210 for a special offer."}],
        }
    })

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    async def fake_answer(question, response_language, evidence_block, history=None, **kwargs):
        captured["messages"] = [{"role": "user", "content": evidence_block}]
        return "Construction is expected to begin in April 2027 [S1]."

    async def fake_verify(answer, evidence_block, valid_ids):
        captured["verification"] = evidence_block
        return answer, {"S1"}, True

    monkeypatch.setattr(ai, "generate_grounded_answer", fake_answer)
    monkeypatch.setattr(ai, "verify_grounded_answer", fake_verify)
    result = await ai.learning_chat(
        LearningChatRequest(
            document_id=document_id,
            question="When will construction begin?",
            response_language="en",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert "April 2027" in result.answer
    assert result.model == "Local GGUF newspaper assistant + second-pass evidence review"
    assert result.sources and result.sources[0].reference_id == 1
    assert result.sources[0].page_number == 1
    assert result.sources[0].chunk_id
    assert result.sources[0].score > 0
    assert result.sources[0].retrieval_method == "bm25"
    assert result.sources[0].bm25_score > 0
    assert "[S1]" in captured["messages"][-1]["content"]
    assert "BUY NOW" not in captured["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_learning_chat_abstains_when_retrieval_finds_no_matching_evidence(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        original_filename="district-planning-notes.pdf",
        source_language="en",
        ocr_text="The district announced a new public hospital in the northern block.",
    )
    document.ocr_structured = _classified_newspaper_structure(document.ocr_text)

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    result = await ai.learning_chat(
        LearningChatRequest(
            document_id=document_id,
            question="What was the cricket score?",
            response_language="en",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert not result.sources
    assert "couldn't verify" in result.answer.lower()


@pytest.mark.asyncio
async def test_learning_chat_rejects_documents_not_owned_by_the_user():
    class FakeDatabase:
        async def scalar(self, statement):
            return None

    with pytest.raises(HTTPException) as error:
        await ai.learning_chat(
            LearningChatRequest(
                document_id=uuid4(),
                question="What happened?",
            ),
            SimpleNamespace(id=uuid4()),
            FakeDatabase(),
        )
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_learning_chat_translates_question_into_document_language_for_retrieval(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        original_filename="bangla-class-notes.pdf",
        source_language="bn",
        ocr_text="জলচক্রে সূর্যের তাপে নদী, হ্রদ ও সমুদ্রের জল বাষ্পীভূত হয়। জলীয় বাষ্প উপরে উঠে ঠান্ডা হয়ে ঘনীভূত হয়.",
    )
    document.ocr_structured = _classified_newspaper_structure(document.ocr_text)

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    async def fake_translate(text, source_language, target_language):
        captured["translation"] = (text, source_language, target_language)
        return "জলচক্রে বাষ্পীভবনের কারণ কী?"

    async def fake_answer(question, response_language, evidence_block, history=None, **kwargs):
        captured["chat"] = evidence_block
        return "The lecture notes explain that solar heat causes evaporation [S1]."

    async def fake_verify(answer, evidence_block, valid_ids):
        return answer, {"S1"}, True

    monkeypatch.setattr(ai, "local_translate_text", fake_translate)
    monkeypatch.setattr(ai, "generate_grounded_answer", fake_answer)
    monkeypatch.setattr(ai, "verify_grounded_answer", fake_verify)

    result = await ai.learning_chat(
        LearningChatRequest(
            document_id=document_id,
            question="What causes evaporation in the water cycle?",
            response_language="en",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert captured["translation"] == ("What causes evaporation in the water cycle?", "en", "bn")
    assert result.sources
    assert "solar heat causes evaporation" in result.answer


@pytest.mark.asyncio
async def test_voice_chat_keeps_spoken_and_answer_languages_independent(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        original_filename="voice-class-notes.pdf",
        source_language="en",
        ocr_text="--- Page 1 ---\nKolkata's municipal body approved a new water project for 42 neighbourhoods.",
    )
    document.ocr_structured = _classified_newspaper_structure(document.ocr_text)

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    async def fake_translate(text, source_language, target_language):
        captured["translation"] = (text, source_language, target_language)
        return "Kolkata water project"

    async def fake_answer(question, response_language, evidence_block, history=None, **kwargs):
        captured["messages"] = [{"role": "system", "content": "Answer in Hindi."}, {"role": "user", "content": evidence_block}]
        return "नगर निगम ने नई जल परियोजना को मंजूरी दी [S1]।"

    async def fake_verify(answer, evidence_block, valid_ids):
        return answer, {"S1"}, True

    monkeypatch.setattr(ai, "local_translate_text", fake_translate)
    monkeypatch.setattr(ai, "generate_grounded_answer", fake_answer)
    monkeypatch.setattr(ai, "verify_grounded_answer", fake_verify)

    result = await ai.learning_chat(
        LearningChatRequest(
            document_id=document_id,
            question="কলকাতার জল প্রকল্প কে অনুমোদন করেছে?",
            response_language="hi",
            detected_language="bn-IN",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert captured["translation"] == (
        "কলকাতার জল প্রকল্প কে অনুমোদন করেছে?",
        "bn",
        "en",
    )
    assert result.response_language == "hi"
    assert result.model == "Local GGUF newspaper assistant + second-pass evidence review"
    assert "Hindi" in captured["messages"][0]["content"]
    assert "[S1]" in result.answer


@pytest.mark.asyncio
async def test_voice_chat_falls_back_to_selected_language_when_detected_language_is_unsupported(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        original_filename="voice-class-notes.pdf",
        source_language="en",
        ocr_text="--- Page 1 ---\nThe city council approved a new water project for 42 neighbourhoods.",
    )
    document.ocr_structured = _classified_newspaper_structure(document.ocr_text)

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    async def fake_translate(text, source_language, target_language):
        return "city council approved water project"

    async def fake_answer(question, response_language, evidence_block, history=None, **kwargs):
        captured["system"] = f"Answer in {ai.CHAT_LANGUAGE_NAMES.get(response_language, response_language)}."
        return "The council approved a water project [S1]."

    async def fake_verify(answer, evidence_block, valid_ids):
        return answer, {"S1"}, True

    monkeypatch.setattr(ai, "local_translate_text", fake_translate)
    monkeypatch.setattr(ai, "generate_grounded_answer", fake_answer)
    monkeypatch.setattr(ai, "verify_grounded_answer", fake_verify)
    result = await ai.learning_chat(
        LearningChatRequest(
            document_id=document_id,
            question="এই প্রকল্পটি কে অনুমোদন করেছে?",
            response_language="hi",
            detected_language="as-IN",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert result.response_language == "hi"
    assert "Hindi" in captured["system"]


@pytest.mark.asyncio
async def test_learning_chat_searches_selected_documents_and_keeps_only_verified_claims(monkeypatch):
    first_id = uuid4()
    second_id = uuid4()
    user_id = uuid4()
    documents = [
        SimpleNamespace(
            id=first_id,
            user_id=user_id,
            status=ProcessingStatus.completed,
            source_language="en",
            original_filename="council.pdf",
            ocr_text=(
                "--- Page 1 ---\nAn unrelated item about a school.\n"
                "--- Page 2 ---\nThe council approved a river project last week."
            ),
        ),
        SimpleNamespace(
            id=second_id,
            user_id=user_id,
            status=ProcessingStatus.completed,
            source_language="en",
            original_filename="follow-up.pdf",
            ocr_text="--- Page 1 ---\nAn unrelated item about a library.\n--- Page 2 ---\nRiver project construction begins in May 2027.",
        ),
    ]
    for document in documents:
        document.ocr_structured = _classified_newspaper_structure(document.ocr_text)

    class ResultRows:
        def all(self):
            return documents

    class FakeDatabase:
        async def scalars(self, statement):
            return ResultRows()

    captured = {}

    async def fake_answer(question, response_language, evidence_block, history=None, **kwargs):
        captured["answer_prompt"] = evidence_block
        return "The council approved a river project [S1]. Construction begins next week [S2]."

    async def fake_verify(answer, evidence_block, valid_ids):
        captured["verification_prompt"] = evidence_block
        return "The council approved a river project [S1].", {"S1"}, False

    monkeypatch.setattr(ai, "generate_grounded_answer", fake_answer)
    monkeypatch.setattr(ai, "verify_grounded_answer", fake_verify)
    result = await ai.learning_chat(
        LearningChatRequest(
            document_ids=[first_id, second_id],
            question="Compare what the council approved and when the river project begins.",
            response_language="en",
            page_ranges=[
                {"document_id": first_id, "first_page": 2, "last_page": 2},
                {"document_id": second_id, "first_page": 2, "last_page": 2},
            ],
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert result.claims_verified is False
    assert "approved a river project" in result.answer
    assert "Construction begins next week" not in result.answer
    assert all(source.page_number == 2 for source in result.sources)
    assert "council.pdf" in captured["answer_prompt"]
    assert "follow-up.pdf" in captured["answer_prompt"]
    assert "Page 1" not in captured["answer_prompt"]


@pytest.mark.asyncio
async def test_learning_chat_rejects_a_page_range_outside_the_document():
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        source_language="en",
        original_filename="one-page.pdf",
        ocr_text="--- Page 1 ---\nA local council approved a water project.",
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    with pytest.raises(HTTPException) as error:
        await ai.learning_chat(
            LearningChatRequest(
                document_ids=[document_id],
                question="What did the council approve?",
                page_ranges=[{"document_id": document_id, "first_page": 1, "last_page": 2}],
            ),
            SimpleNamespace(id=user_id),
            FakeDatabase(),
        )
    assert error.value.status_code == 422

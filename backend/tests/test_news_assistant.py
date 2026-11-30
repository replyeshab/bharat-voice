from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import ai
from app.api.ai import NewsChatRequest
from app.models.entities import ProcessingStatus
from app.services.news_assistant import chunk_article, retrieve_evidence
from app.services.sarvam import SarvamClient


def test_article_chunking_retains_pdf_page_numbers_and_paragraphs():
    source = (
        "--- Page 1 ---\n"
        "The Kolkata Municipal Corporation approved a new water project.\n\n"
        "The project will serve 42 neighbourhoods.\n"
        "--- Page 2 ---\n"
        "Construction is expected to begin in April 2027."
    )

    chunks = chunk_article(source, max_chars=80)

    assert chunks
    assert chunks[0][0] == 1
    assert any(page == 1 and "42 neighbourhoods" in text for page, text in chunks)
    assert any(page == 2 and "April 2027" in text for page, text in chunks)


def test_bm25_retrieval_finds_the_passage_with_matching_news_facts():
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


def test_unicode_tokenization_retrieves_bengali_passages():
    source = "কলকাতায় নতুন জল প্রকল্পের অনুমোদন দিয়েছে পুরসভা।"
    evidence = retrieve_evidence(source, "কলকাতায় জল প্রকল্প")

    assert evidence
    assert "জল প্রকল্প" in evidence[0].text


@pytest.mark.asyncio
async def test_news_chat_is_document_scoped_and_returns_cited_source_passages(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        source_language="en",
        ocr_text=(
            "--- Page 1 ---\n"
            "The Kolkata Municipal Corporation approved a new water project. "
            "The project will serve 42 neighbourhoods and construction will begin in April 2027."
        ),
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_chat(self, messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return "Construction is expected to begin in April 2027 [S1]."

    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)
    result = await ai.news_chat(
        NewsChatRequest(
            document_id=document_id,
            question="When will construction begin?",
            response_language="en",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert "April 2027" in result.answer
    assert result.model == ai.settings.sarvam_conversation_model
    assert result.sources and result.sources[0].reference_id == 1
    assert result.sources[0].page_number == 1
    assert captured["kwargs"]["model"] == "sarvam-105b-conversations"
    assert "[S1]" in captured["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_news_chat_abstains_when_retrieval_finds_no_matching_evidence(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        source_language="en",
        ocr_text="The district announced a new public hospital in the northern block.",
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def unexpected_chat(*args, **kwargs):
        raise AssertionError("The LLM must not be called without retrieved evidence.")

    monkeypatch.setattr(SarvamClient, "chat_completion", unexpected_chat)
    result = await ai.news_chat(
        NewsChatRequest(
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
async def test_news_chat_rejects_documents_not_owned_by_the_user():
    class FakeDatabase:
        async def scalar(self, statement):
            return None

    with pytest.raises(HTTPException) as error:
        await ai.news_chat(
            NewsChatRequest(
                document_id=uuid4(),
                question="What happened?",
            ),
            SimpleNamespace(id=uuid4()),
            FakeDatabase(),
        )
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_news_chat_translates_question_into_document_language_for_retrieval(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        source_language="bn",
        ocr_text="কলকাতায় নতুন জল প্রকল্পের অনুমোদন দিয়েছে পুরসভা। প্রকল্পটি ৪২টি এলাকায় জল সরবরাহ করবে।",
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_translate(self, text, source_language, target_language):
        captured["translation"] = (text, source_language, target_language)
        return "কলকাতা জল প্রকল্প"

    async def fake_chat(self, messages, **kwargs):
        captured["chat"] = messages[-1]["content"]
        return "The article says the municipal body approved a new water project [S1]."

    monkeypatch.setattr(SarvamClient, "translate", fake_translate)
    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)

    result = await ai.news_chat(
        NewsChatRequest(
            document_id=document_id,
            question="What did the city approve?",
            response_language="en",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert captured["translation"] == ("What did the city approve?", "en", "bn")
    assert result.sources
    assert "approved a new water project" in result.answer


@pytest.mark.asyncio
async def test_voice_chat_keeps_spoken_and_answer_languages_independent(monkeypatch):
    document_id = uuid4()
    user_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        status=ProcessingStatus.completed,
        source_language="en",
        ocr_text="--- Page 1 ---\nKolkata's municipal body approved a new water project for 42 neighbourhoods.",
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_translate(self, text, source_language, target_language):
        captured["translation"] = (text, source_language, target_language)
        return "Kolkata water project"

    async def fake_chat(self, messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return "नगर निगम ने नई जल परियोजना को मंजूरी दी [S1]।"

    monkeypatch.setattr(SarvamClient, "translate", fake_translate)
    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)

    result = await ai.news_chat(
        NewsChatRequest(
            document_id=document_id,
            question="कोलकाता में जल परियोजना को किसने मंजूरी दी?",
            response_language="hi",
            detected_language="bn-IN",
        ),
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert captured["translation"] == (
        "कोलकाता में जल परियोजना को किसने मंजूरी दी?",
        "bn",
        "en",
    )
    assert result.response_language == "hi"
    assert result.model == ai.settings.sarvam_conversation_model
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
        source_language="en",
        ocr_text="--- Page 1 ---\nThe city council approved a new water project for 42 neighbourhoods.",
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return document

    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_translate(self, text, source_language, target_language):
        return "city council approved water project"

    async def fake_chat(self, messages, **kwargs):
        captured["system"] = messages[0]["content"]
        return "The council approved a water project [S1]."

    monkeypatch.setattr(SarvamClient, "translate", fake_translate)

    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)
    result = await ai.news_chat(
        NewsChatRequest(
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

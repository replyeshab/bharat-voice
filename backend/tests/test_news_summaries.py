import pytest

from app.services.sarvam import SarvamClient


@pytest.mark.asyncio
async def test_news_summary_uses_structured_fact_preserving_prompt(monkeypatch):
    client = object.__new__(SarvamClient)
    captured = {}

    async def fake_chat(self, messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return "IN SHORT\nThe council approved the project.\n\nKEY DETAILS\n- It will serve 42 neighbourhoods."

    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)
    source = "The council approved a water project. The project will serve 42 neighbourhoods."

    result = await client.summarize(source, max_sentences=3, output_language="Bengali")

    assert "IN SHORT" in result
    prompt = captured["messages"][-1]["content"]
    assert "KEY DETAILS" in prompt
    assert "NAMES, PLACES & NUMBERS" in prompt
    assert "WHAT REMAINS UNCLEAR" in prompt
    assert "42 neighbourhoods" in prompt
    assert "Bengali" in prompt
    assert captured["kwargs"]["temperature"] == 0.15


@pytest.mark.asyncio
async def test_long_news_summary_uses_map_reduce_and_includes_all_segments(monkeypatch):
    client = object.__new__(SarvamClient)
    calls = []

    async def fake_chat(self, messages, **kwargs):
        calls.append(messages[-1]["content"])
        if "Segment 1 of" in messages[-1]["content"]:
            return "Fact ledger 1: opening details."
        if "Segment 2 of" in messages[-1]["content"]:
            return "Fact ledger 2: later details."
        return "Complete fact-preserving brief."

    monkeypatch.setattr(SarvamClient, "chat_completion", fake_chat)
    source = ("OPENING FACT Alpha. " * 360) + ("LATER FACT Omega. " * 360)

    result = await client.summarize(source, max_sentences=4, output_language="English")

    assert result == "Complete fact-preserving brief."
    assert len(calls) >= 3
    assert any("Segment 1 of" in prompt for prompt in calls)
    assert any("Segment 2 of" in prompt for prompt in calls)
    assert any("Fact ledger 1" in prompt and "Fact ledger 2" in prompt for prompt in calls)


@pytest.mark.asyncio
async def test_empty_article_is_rejected_before_model_call():
    client = object.__new__(SarvamClient)

    with pytest.raises(Exception, match="no readable article text"):
        await client.summarize("   ")

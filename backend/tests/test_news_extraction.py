import json

import pytest

from app.services.news_extraction import (
    _candidate,
    _parse_json,
    extract_news_stories,
    split_segments,
)
from app.services.sarvam import SarvamProviderError


def test_split_segments_retains_page_numbers_and_paragraph_boundaries():
    source = (
        "--- Page 1 ---\n"
        "The city council approved a new water project.\n\n"
        "The project will serve 42 neighbourhoods.\n"
        "--- Page 2 ---\n"
        "Construction begins in April 2027."
    )

    segments = split_segments(source)

    assert len(segments) == 3
    assert segments[0]["page_number"] == 1
    assert "42 neighbourhoods" in segments[1]["text"]
    assert segments[2]["page_number"] == 2


def test_candidate_rejects_advertorial_without_verifiable_source_quote():
    segment = {
        "segment_id": 1,
        "page_number": 1,
        "text": "Special offer! Buy a new apartment today and call our sales team for a discount.",
    }
    ad_candidate = {
        "headline": "Special apartment offer",
        "section": "business",
        "article_text": "A property company is selling apartments.",
        "summary": "A company is promoting new apartments.",
        "narration": "A company is promoting apartments.",
        "evidence_quotes": ["The city council approved a new water project."],
    }

    assert _candidate(ad_candidate, segment) is None


def test_candidate_requires_quote_that_exists_in_original_ocr():
    source_quote = "The city council approved a new water project for the eastern wards."
    segment = {"segment_id": 1, "page_number": 3, "text": source_quote}
    row = {
        "headline": "Council approves water project",
        "section": "local",
        "article_text": source_quote,
        "summary": "The council approved a water project.",
        "narration": "The city council has approved a new water project for the eastern wards.",
        "key_points": ["The project serves eastern wards."],
        "people": [],
        "places": ["Kolkata"],
        "dates_and_figures": [],
        "evidence_quotes": [source_quote],
    }

    candidate = _candidate(row, segment)

    assert candidate is not None
    assert candidate["page_numbers"] == [3]
    assert candidate["evidence_quotes"] == [source_quote]


def test_json_parser_accepts_json_wrapped_in_model_fences():
    assert _parse_json('Here is the result:\n```json\n{"stories": []}\n```') == {"stories": []}


@pytest.mark.asyncio
async def test_editorial_pipeline_merges_candidate_and_keeps_source_evidence():
    source_quote = "The city council approved a new water project for the eastern wards."
    source = f"--- Page 1 ---\n{source_quote}"

    class FakeClient:
        def __init__(self):
            self.calls = 0
            self.models = []

        async def chat_completion(self, messages, **kwargs):
            self.calls += 1
            self.models.append(kwargs["model"])
            if self.calls == 1:
                return json.dumps({
                    "stories": [{
                        "headline": "Council approves water project",
                        "section": "local",
                        "article_text": source_quote,
                        "summary": "The council approved a water project for the eastern wards.",
                        "narration": "The city council has approved a new water project for the eastern wards.",
                        "key_points": ["The project concerns the eastern wards."],
                        "people": [],
                        "places": ["Kolkata"],
                        "dates_and_figures": [],
                        "evidence_quotes": [source_quote],
                    }]
                })
            return json.dumps({
                "stories": [{
                    "candidate_ids": ["C1"],
                    "headline": "Council approves water project",
                    "section": "local",
                    "article_text": source_quote,
                    "summary": "The council approved a water project for the eastern wards.",
                    "narration": "The city council has approved a new water project for the eastern wards.",
                    "key_points": ["The project concerns the eastern wards."],
                    "people": [],
                    "places": ["Kolkata"],
                    "dates_and_figures": [],
                }]
            })

    client = FakeClient()
    result = await extract_news_stories(client, source, "en")

    assert len(result["stories"]) == 1
    assert result["stories"][0]["headline"] == "Council approves water project"
    assert result["stories"][0]["source_quotes"] == [source_quote]
    assert result["stories"][0]["page_numbers"] == [1]
    assert result["segments_reviewed"] == 1
    assert client.calls == 2
    assert client.models == ["sarvam-105b", "sarvam-105b"]


@pytest.mark.asyncio
async def test_editorial_pipeline_returns_empty_when_only_ads_are_detected():
    class FakeClient:
        async def chat_completion(self, messages, **kwargs):
            return json.dumps({
                "stories": [{
                    "headline": "Limited time property offer",
                    "section": "business",
                    "article_text": "Buy this apartment now.",
                    "summary": "A property advertisement.",
                    "narration": "A property company advertises apartments.",
                    "evidence_quotes": ["This fabricated quote does not appear in OCR."],
                }]
            })

    result = await extract_news_stories(
        FakeClient(),
        "SPECIAL OFFER: Buy this apartment now and call our sales team.",
        "en",
    )

    assert result["stories"] == []
    assert "No verifiable" in result["message"]


@pytest.mark.asyncio
async def test_editorial_pipeline_caps_segments_to_control_provider_cost():
    source = "\n".join(
        f"--- Page {page} ---\n" + ("A" * 5601) + "."
        for page in range(1, 6)
    )

    class NeverCalledClient:
        async def chat_completion(self, *args, **kwargs):
            raise AssertionError("The cost guard must run before any model request.")

    with pytest.raises(SarvamProviderError, match="capped at 8"):
        await extract_news_stories(NeverCalledClient(), source, "en")

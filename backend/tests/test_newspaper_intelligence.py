from app.services.newspaper_intelligence import (
    build_newspaper_structure,
    classify_newspaper_block,
)


def test_explicit_ad_layout_is_separated_from_news():
    result = classify_newspaper_block({
        "layout_tag": "advertisement",
        "text": "Buy now and call 9876543210 for details.",
    })
    assert result["kind"] == "advertisement"
    assert result["include_in_news"] is False
    assert result["confidence"] == 0.99


def test_classified_layout_is_not_treated_as_editorial():
    result = classify_newspaper_block({
        "layout_tag": "classified_text",
        "text": "Wanted experienced accountant. Contact 9876543210.",
    })
    assert result["kind"] == "classified"
    assert result["include_in_news"] is False


def test_promotional_copy_with_contact_is_flagged_for_review():
    result = classify_newspaper_block({
        "layout_tag": "text",
        "text": "Special offer! Visit us today for a 30 percent discount. Call 9876543210.",
    })
    assert result["kind"] == "advertisement_candidate"
    assert result["needs_review"] is True
    assert result["include_in_news"] is False


def test_editorial_paragraph_is_retained_as_news_candidate():
    result = classify_newspaper_block({
        "layout_tag": "paragraph",
        "text": (
            "The state government announced a new public transport policy on Tuesday. "
            "Officials said the proposal would be reviewed by the cabinet next week."
        ),
    })
    assert result["kind"] == "news_text_candidate"
    assert result["include_in_news"] is True


def test_short_uncertain_block_is_not_silently_promoted_to_news():
    result = classify_newspaper_block({"layout_tag": "text", "text": "Call today 9876543210"})
    assert result["kind"] in {"advertisement_candidate", "ambiguous"}
    assert result["include_in_news"] is False


def test_newspaper_structure_preserves_source_text_and_separates_inventory():
    original = "The council approved the new road project after a public consultation."
    pages = [{
        "page_num": 1,
        "blocks": [
            {"block_id": "news-1", "layout_tag": "paragraph", "text": original},
            {"block_id": "ad-1", "layout_tag": "advertisement", "text": "Contact our office today."},
        ],
    }]
    result = build_newspaper_structure(pages)

    assert pages[0]["blocks"][0]["text"] == original
    assert result["counts"]["news_candidates"] == 1
    assert result["counts"]["advertisements"] == 1
    assert result["news_blocks"][0]["text"] == original
    assert result["advertisements"][0]["text"] == "Contact our office today."
    assert result["policy"]["source_ocr_is_immutable"] is True

def test_article_grouping_stops_at_advertisement_boundaries():
    pages = [{
        "page_num": 1,
        "blocks": [
            {"block_id": "headline", "layout_tag": "headline", "text": "Council approves new transport plan"},
            {"block_id": "body-1", "layout_tag": "paragraph", "text": "The council approved a new transport plan after a public consultation."},
            {"block_id": "ad", "layout_tag": "advertisement", "text": "Contact our office today."},
            {"block_id": "headline-2", "layout_tag": "headline", "text": "Hospitals expand emergency services"},
            {"block_id": "body-2", "layout_tag": "paragraph", "text": "Hospitals will extend emergency services across the district next month."},
        ],
    }]
    result = build_newspaper_structure(pages)

    assert len(result["articles"]) == 2
    assert result["articles"][0]["headline"] == "Council approves new transport plan"
    assert "Hospitals expand" not in result["articles"][0]["text"]
    assert result["articles"][1]["headline"] == "Hospitals expand emergency services"
    assert result["counts"]["advertisements"] == 1


def test_unverified_ocr_block_is_excluded_from_editorial_content():
    result = classify_newspaper_block({
        "layout_tag": "paragraph",
        "text": "The council approved a new public transport policy on Tuesday.",
        "ocr_verification": {
            "status": "disagreement",
            "needs_human_review": True,
        },
    })
    assert result["kind"] == "ambiguous"
    assert result["include_in_news"] is False
    assert result["needs_review"] is True


def test_explicit_ad_label_is_still_classified_when_ocr_needs_review():
    result = classify_newspaper_block({
        "layout_tag": "advertisement",
        "text": "Contact our office today.",
        "ocr_verification": {
            "status": "disagreement",
            "needs_human_review": True,
        },
    })
    assert result["kind"] == "advertisement"
    assert result["include_in_news"] is False


def test_long_unlabelled_block_is_review_only_not_automatically_news():
    result = classify_newspaper_block({
        "layout_tag": "",
        "text": (
            "The local authority announced a major public infrastructure project "
            "that will connect several communities across the district."
        ),
    })
    assert result["kind"] == "ambiguous"
    assert result["include_in_news"] is False
    assert result["needs_review"] is True

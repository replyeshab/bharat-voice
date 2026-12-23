"""Deterministic, evidence-preserving newspaper content classification.

This module does not delete or rewrite OCR text. It labels layout blocks with
conservative classes and exposes only high-confidence editorial blocks as
news candidates. Ambiguous blocks stay reviewable instead of being guessed.
"""
from __future__ import annotations

import re
from typing import Any

_AD_LABEL = re.compile(r"\b(ad|advert|advertisement|sponsored|paid\s+content|advertorial)\b", re.I)
_CLASSIFIED_LABEL = re.compile(r"\b(classifieds?|wanted|situations\s+vacant|property\s+for\s+sale)\b", re.I)
_EDITORIAL_LABEL = re.compile(r"\b(headline|title|heading|paragraph|body\s*text|article|text)\b", re.I)
_HEADLINE_LABEL = re.compile(r"\b(headline|title|heading|section\s*header)\b", re.I)
_CAPTION_LABEL = re.compile(r"\b(caption|photo\s*caption|image\s*caption)\b", re.I)
_FURNITURE_LABEL = re.compile(r"\b(page\s*number|header|footer|masthead|folio|running\s*head)\b", re.I)
_PROMO_TERMS = re.compile(
    r"\b(call\s+now|book\s+now|visit\s+us|limited\s+offer|special\s+offer|"
    r"discount|sale\s+up\s+to|free\s+trial|contact\s+us|whatsapp|"
    r"admission\s+open|buy\s+now|subscribe\s+now|helpline|toll\s*free)\b",
    re.I,
)
_CONTACT = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://\S+|www\.\S+)")
_MONEY = re.compile(r"(?:₹|Rs\.?\s?\d|INR\s?\d|\d+\s?%\s?(?:off|discount))", re.I)
_WORD = re.compile(r"[\w]+", re.UNICODE)


def _tag(block: dict[str, Any]) -> str:
    return str(block.get("layout_tag") or block.get("detected_kind") or "").strip().lower().replace("_", " ")


def _text(block: dict[str, Any]) -> str:
    return re.sub(r"\s+", " ", str(block.get("text") or "")).strip()


def classify_newspaper_block(block: dict[str, Any]) -> dict[str, Any]:
    """Return a conservative class, confidence, rationale and inclusion policy."""
    label = _tag(block)
    text = _text(block)
    words = _WORD.findall(text)
    explicit_ad = bool(_AD_LABEL.search(label))
    explicit_classified = bool(_CLASSIFIED_LABEL.search(label))
    explicit_caption = bool(_CAPTION_LABEL.search(label))
    explicit_furniture = bool(_FURNITURE_LABEL.search(label))

    if explicit_ad or explicit_classified:
        kind = "classified" if explicit_classified else "advertisement"
        return {
            "kind": kind, "confidence": 0.99, "reasons": ["explicit_layout_label"],
            "include_in_news": False, "needs_review": False,
        }
    if explicit_caption:
        return {
            "kind": "caption", "confidence": 0.96, "reasons": ["caption_layout_label"],
            "include_in_news": False, "needs_review": False,
        }
    if explicit_furniture:
        return {
            "kind": "page_furniture", "confidence": 0.98, "reasons": ["page_furniture_layout_label"],
            "include_in_news": False, "needs_review": False,
        }

    ocr_check = block.get("ocr_verification")
    if isinstance(ocr_check, dict) and ocr_check.get("status") != "corroborated":
        return {
            "kind": "ambiguous",
            "confidence": 0.0,
            "reasons": ["independent_ocr_verification_failed_or_unavailable"],
            "include_in_news": False,
            "needs_review": True,
        }

    promo_hits = len(_PROMO_TERMS.findall(text))
    contact_hits = len(_CONTACT.findall(text))
    money_hits = len(_MONEY.findall(text))
    short_block = len(words) <= 42
    commercial_signal = (
        promo_hits >= 1 and (contact_hits >= 1 or money_hits >= 1 or len(words) <= 24)
    ) or (
        contact_hits >= 1 and short_block and (money_hits >= 1 or promo_hits >= 1 or len(words) <= 18)
    )
    if commercial_signal and short_block:
        score = 0.84 if promo_hits and (contact_hits or money_hits) else 0.76
        return {
            "kind": "advertisement_candidate", "confidence": score,
            "reasons": ["promotional_language" if promo_hits else "commercial_contact_details",
                        *(["contact_or_url"] if contact_hits else []),
                        *(["price_or_discount"] if money_hits else [])],
            "include_in_news": False, "needs_review": True,
        }

    if not text:
        return {
            "kind": "non_text_region", "confidence": 0.9, "reasons": ["no_ocr_text"],
            "include_in_news": False, "needs_review": True,
        }
    if len(words) < 4:
        return {
            "kind": "ambiguous", "confidence": 0.35, "reasons": ["too_little_text_to_classify"],
            "include_in_news": False, "needs_review": True,
        }

    # Layout labels are strong signals for article text; generic "text" alone
    # is not enough to exclude commercial material, so only label editorial as
    # a candidate and retain page evidence for later article segmentation.
    if _EDITORIAL_LABEL.search(label):
        return {
            "kind": "news_text_candidate", "confidence": 0.82,
            "reasons": ["editorial_layout_label"],
            "include_in_news": True, "needs_review": False,
        }
    if len(words) >= 12:
        return {
            "kind": "ambiguous", "confidence": 0.66,
            "reasons": ["paragraph_length_without_editorial_layout_evidence"],
            "include_in_news": False, "needs_review": True,
        }
    return {
        "kind": "ambiguous", "confidence": 0.45, "reasons": ["insufficient_layout_evidence"],
        "include_in_news": False, "needs_review": True,
    }


def build_newspaper_structure(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Annotate existing page blocks and build separate news/ad/review inventories."""
    news_blocks: list[dict[str, Any]] = []
    advertisements: list[dict[str, Any]] = []
    classified: list[dict[str, Any]] = []
    advertisement_candidates: list[dict[str, Any]] = []
    review: list[dict[str, Any]] = []
    page_summaries: list[dict[str, Any]] = []
    articles: list[dict[str, Any]] = []

    for page in pages:
        page_number = int(page.get("page_num") or page.get("page") or 1)
        blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
        page_news: list[dict[str, Any]] = []
        page_ads: list[dict[str, Any]] = []
        page_articles: list[dict[str, Any]] = []
        current_article: dict[str, Any] | None = None
        for block in blocks:
            if not isinstance(block, dict):
                continue
            classification = classify_newspaper_block(block)
            block["newspaper_classification"] = classification
            item = {
                "page": page_number,
                "block_id": block.get("block_id") or block.get("region_id"),
                "text": _text(block),
                "layout_tag": block.get("layout_tag"),
                "bbox_norm": block.get("bbox_norm"),
                "classification": classification,
                "ocr_verification": block.get("ocr_verification"),
            }
            kind = classification["kind"]
            if kind == "advertisement":
                if current_article and current_article.get("blocks"):
                    page_articles.append(current_article)
                    current_article = None
                advertisements.append(item)
                page_ads.append(item)
            elif kind == "classified":
                if current_article and current_article.get("blocks"):
                    page_articles.append(current_article)
                    current_article = None
                classified.append(item)
                page_ads.append(item)
            elif classification["include_in_news"]:
                news_blocks.append(item)
                page_news.append(item)
                if _HEADLINE_LABEL.search(_tag(block)):
                    if current_article and current_article.get("blocks"):
                        page_articles.append(current_article)
                    current_article = {
                        "page": page_number,
                        "headline": item["text"],
                        "text": item["text"],
                        "blocks": [item],
                        "confidence": classification["confidence"],
                    }
                else:
                    if current_article is None:
                        current_article = {
                            "page": page_number,
                            "headline": None,
                            "text": "",
                            "blocks": [],
                            "confidence": classification["confidence"],
                        }
                    current_article["blocks"].append(item)
                    current_article["text"] = "\n".join(
                        part for part in [current_article.get("text"), item["text"]] if part
                    )
                    current_article["confidence"] = min(
                        float(current_article.get("confidence", 1.0)),
                        float(classification["confidence"]),
                    )
            elif kind == "advertisement_candidate":
                if current_article and current_article.get("blocks"):
                    page_articles.append(current_article)
                    current_article = None
                advertisement_candidates.append(item)
                review.append(item)
            elif classification["needs_review"]:
                if current_article and current_article.get("blocks"):
                    page_articles.append(current_article)
                    current_article = None
                review.append(item)
            else:
                if current_article and current_article.get("blocks"):
                    page_articles.append(current_article)
                    current_article = None
        if current_article and current_article.get("blocks"):
            page_articles.append(current_article)
        for article_index, article in enumerate(page_articles, start=1):
            article["article_id"] = f"p{page_number}-article-{article_index}"
            articles.append(article)
        page_summaries.append({
            "page": page_number,
            "news_candidate_blocks": len(page_news),
            "advertisement_blocks": len(page_ads),
            "review_blocks": sum(1 for item in review if item["page"] == page_number),
        })

    return {
        "version": "newspaper-classifier-v2",
        "status": "candidate_classification_requires_evaluation",
        "news_blocks": news_blocks,
        "articles": articles,
        "advertisements": advertisements,
        "classifieds": classified,
        "advertisement_candidates": advertisement_candidates,
        "review_blocks": review,
        "page_summary": page_summaries,
        "counts": {
            "news_candidates": len(news_blocks),
            "articles": len(articles),
            "advertisements": len(advertisements),
            "classifieds": len(classified),
            "advertisement_candidates": len(advertisement_candidates),
            "needs_review": len(review),
        },
        "policy": {
            "source_ocr_is_immutable": True,
            "uncertain_blocks_are_not_silently_promoted_to_news": True,
            "ad_candidates_are_excluded_from_news_candidates": True,
            "note": "Heuristic candidates require labelled-newspaper evaluation before production claims.",
        },
    }

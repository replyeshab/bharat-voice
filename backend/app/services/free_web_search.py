"""Free web-search adapter for questions that need external/current information.

Uses the public DDGS metasearch library without API credentials. Search results are
untrusted snippets; they are cited as web sources and never override uploaded notes.
"""
from __future__ import annotations

import asyncio
import re
from urllib.parse import urlsplit


class WebSearchError(RuntimeError):
    """Raised when optional public web search cannot be completed."""


def should_search_web(question: str) -> bool:
    value = (question or "").casefold()
    explicit = (
        "search the web", "search online", "look online", "on the internet",
        "web sources", "external sources", "latest sources", "cite sources",
        "find sources", "current sources",
    )
    freshness = (
        "latest", "current", "today", "yesterday", "this week", "recent",
        "2026", "2025", "newly released", "as of now", "what changed",
        "current version", "latest version", "current price", "recent research",
    )
    return any(term in value for term in (*explicit, *freshness))


def _search_sync(query: str, limit: int) -> list[dict[str, str]]:
    try:
        from ddgs import DDGS

        raw_results = DDGS(timeout=8).text(
            query,
            max_results=max(1, min(limit, 5)),
            safesearch="moderate",
        )
    except Exception as exc:
        raise WebSearchError("Public web search is temporarily unavailable.") from exc

    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_results or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("href") or item.get("url") or "").strip()
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            continue
        if url in seen:
            continue
        seen.add(url)
        title = re.sub(r"\s+", " ", str(item.get("title") or "Untitled source")).strip()[:240]
        snippet = re.sub(r"\s+", " ", str(item.get("body") or item.get("snippet") or "")).strip()[:900]
        if not snippet:
            continue
        results.append({
            "title": title,
            "url": url[:2000],
            "snippet": snippet,
            "domain": parts.hostname.lower(),
        })
    return results


async def search_web(query: str, limit: int = 5) -> list[dict[str, str]]:
    if not (query or "").strip():
        return []
    return await asyncio.to_thread(_search_sync, query.strip()[:500], limit)

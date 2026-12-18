"""web_search.py: web tools for the agent.

Tavily is the primary provider for all three tools: search, extract (read given URLs) and crawl
(follow links from a start page). Each returns a plain dict with an `error` field instead of raising,
so a failing call never crashes the agent loop. DuckDuckGo remains only as a last-resort fallback for
search when Tavily is unavailable.
"""

import os
from typing import Dict, List

from dotenv import load_dotenv

load_dotenv()

TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY")


def _fallback_http_search(query: str) -> Dict:
    """Zero-dependency fallback search using DuckDuckGo HTML / web scraping."""
    import re
    import urllib.parse
    import urllib.request

    results = []
    try:
        encoded = urllib.parse.quote_plus(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            },
        )
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
            # Extract snippet text from result items
            snippets = re.findall(
                r'class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL
            )
            urls = re.findall(
                r'class="result__url"[^>]*href="([^"]*)"', html, re.DOTALL
            )
            titles = re.findall(
                r'class="result__title"[^>]*>(.*?)</a>', html, re.DOTALL
            )
            for i in range(min(4, len(snippets))):
                clean_snippet = re.sub(r"<[^>]+>", "", snippets[i]).strip()
                clean_title = re.sub(r"<[^>]+>", "", titles[i]).strip() if i < len(titles) else query
                clean_url = urls[i].strip() if i < len(urls) else ""
                results.append({
                    "title": clean_title or query,
                    "url": clean_url,
                    "content": clean_snippet,
                })
    except Exception as e:
        print(f"[web_search] Fallback HTTP search warning: {e}")

    return {
        "query": query,
        "answer": results[0]["content"] if results else "",
        "results": results,
    }


def _fallback_ddg_search(query: str) -> Dict:
    """Fallback search using duckduckgo_search or HTTP fallback if Tavily is unavailable."""
    try:
        from duckduckgo_search import DDGS  # type: ignore
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
            formatted = [
                {
                    "title": r.get("title", ""),
                    "url": r.get("href", r.get("link", "")),
                    "content": r.get("body", r.get("snippet", "")),
                }
                for r in results
            ]
            return {
                "query": query,
                "answer": results[0].get("body", "") if results else "",
                "results": formatted,
            }
    except Exception:
        return _fallback_http_search(query)


# Keep what reaches the model small; the full text is not needed to decide what to do next.
SNIPPET_CHARS = 600
EXTRACT_CHARS = 3500
CRAWL_PAGE_CHARS = 800


def _client():
    """A Tavily client, or None when no key is configured."""
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        return None
    from tavily import TavilyClient

    return TavilyClient(key)


def _clip(text: str | None, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def provider() -> str:
    return "Tavily" if os.environ.get("TAVILY_API_KEY") else "DuckDuckGo"


def search(
    query: str,
    max_results: int = 5,
    topic: str = "general",
    time_range: str | None = None,
    include_domains: List[str] | None = None,
) -> Dict:
    """Web search through Tavily (advanced depth). Falls back to DuckDuckGo if Tavily fails."""
    client = _client()
    if client is not None:
        try:
            kwargs: Dict = dict(
                query=query,
                search_depth="advanced",
                max_results=max(1, min(int(max_results), 10)),
                topic=topic if topic in ("general", "news", "finance") else "general",
                include_favicon=True,
                include_usage=True,
                timeout=45,
            )
            if time_range in ("day", "week", "month", "year"):
                kwargs["time_range"] = time_range
            if include_domains:
                kwargs["include_domains"] = include_domains
            res = client.search(**kwargs)
            return {
                "provider": "Tavily",
                "error": None,
                "usage": res.get("usage"),
                "results": [
                    {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "content": _clip(r.get("content"), SNIPPET_CHARS),
                        "score": r.get("score"),
                    }
                    for r in res.get("results", [])
                ],
            }
        except Exception as exc:  # network, auth, credits, rate limit
            tavily_error = f"{exc.__class__.__name__}: {exc}"
    else:
        tavily_error = "TAVILY_API_KEY is not set"
    # Last resort so a Tavily outage does not leave the agent blind.
    fallback = _fallback_ddg_search(query)
    return {
        "provider": "DuckDuckGo",
        "error": f"Tavily unavailable ({tavily_error[:140]}); used DuckDuckGo",
        "usage": None,
        "results": [
            {"title": r.get("title", ""), "url": r.get("url", ""), "content": _clip(r.get("content"), SNIPPET_CHARS), "score": None}
            for r in (fallback.get("results") or [])[:max_results]
        ],
    }


def extract(urls: List[str], query: str | None = None) -> Dict:
    """Read the full text of specific URLs through Tavily extract (advanced depth)."""
    client = _client()
    if client is None:
        return {"provider": "Tavily", "error": "TAVILY_API_KEY is not set", "results": [], "failed": list(urls), "usage": None}
    try:
        kwargs: Dict = dict(
            urls=urls[:5], extract_depth="advanced", include_favicon=True, include_usage=True, timeout=60
        )
        if query:
            kwargs["query"] = query
            kwargs["chunks_per_source"] = 3
        res = client.extract(**kwargs)
        return {
            "provider": "Tavily",
            "error": None,
            "usage": res.get("usage"),
            "results": [
                {"url": r.get("url", ""), "content": _clip(r.get("raw_content"), EXTRACT_CHARS), "chars": len(r.get("raw_content") or "")}
                for r in res.get("results", [])
            ],
            "failed": [f.get("url", "") if isinstance(f, dict) else str(f) for f in res.get("failed_results", [])],
        }
    except Exception as exc:
        return {"provider": "Tavily", "error": f"{exc.__class__.__name__}: {exc}", "results": [], "failed": list(urls), "usage": None}


def crawl(
    url: str,
    instructions: str | None = None,
    limit: int = 10,
    max_depth: int = 2,
    max_breadth: int = 10,
) -> Dict:
    """Follow links from a start page through Tavily crawl and return the pages it read."""
    client = _client()
    if client is None:
        return {"provider": "Tavily", "error": "TAVILY_API_KEY is not set", "results": [], "usage": None}
    try:
        kwargs: Dict = dict(
            url=url,
            limit=max(1, min(int(limit), 20)),
            max_depth=max(1, min(int(max_depth), 3)),
            max_breadth=max(1, min(int(max_breadth), 20)),
            extract_depth="advanced",
            include_favicon=True,
            include_usage=True,
            timeout=120,
        )
        if instructions:
            kwargs["instructions"] = instructions
        res = client.crawl(**kwargs)
        return {
            "provider": "Tavily",
            "error": None,
            "usage": res.get("usage"),
            "results": [
                {"url": r.get("url", ""), "content": _clip(r.get("raw_content"), CRAWL_PAGE_CHARS)}
                for r in res.get("results", [])
            ],
        }
    except Exception as exc:
        return {"provider": "Tavily", "error": f"{exc.__class__.__name__}: {exc}", "results": [], "usage": None}


def web_search(query_list: List[str], search_depth: str = "advanced") -> List[Dict]:
    """Backward-compatible wrapper used by the old pipeline: one Tavily-shaped dict per query."""
    out = []
    for q in query_list:
        r = search(q)
        out.append({"query": q, "answer": None, "results": r["results"]})
    return out

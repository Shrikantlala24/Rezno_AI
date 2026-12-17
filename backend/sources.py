"""Free paper sources beyond arXiv: Semantic Scholar and OpenAlex, plus merge/dedupe.

Every source returns `ArxivPaper` records so ranking, synthesis and the graph work
unchanged. A source that fails returns ([], error) instead of raising, so one flaky API
never sinks a whole search.
"""

import logging
import os
import re
import time
from typing import Dict, List, Tuple

import requests

from models import ArxivPaper

logger = logging.getLogger(__name__)

TIMEOUT = 20
S2_FIELDS = "title,abstract,year,authors,externalIds,openAccessPdf,tldr,citationCount,venue,publicationDate"
_UA = {"User-Agent": "Rezno/0.3 (research agent)"}

SourceResult = Tuple[List[ArxivPaper], str | None]


def _strip_version(arxiv_id: str) -> str:
    return re.sub(r"v\d+$", "", arxiv_id or "")


def search_semantic_scholar(query: str, limit: int = 40) -> SourceResult:
    """Semantic Scholar relevance search. Set S2_API_KEY for a dedicated rate limit."""
    headers = dict(_UA)
    if os.environ.get("S2_API_KEY"):
        headers["x-api-key"] = os.environ["S2_API_KEY"]
    params = {"query": query, "limit": min(limit, 100), "fields": S2_FIELDS}
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    last_error = "unknown error"
    for attempt in range(2):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
            if resp.status_code == 429:
                last_error = "rate limited (set S2_API_KEY for a higher limit)"
                time.sleep(1.5)
                continue
            resp.raise_for_status()
            papers = [p for p in (_s2_to_paper(i) for i in resp.json().get("data", [])) if p]
            return papers, None
        except Exception as exc:  # network, JSON, HTTP errors
            last_error = str(exc)
            break
    logger.warning("semantic scholar failed: %s", last_error)
    return [], f"Semantic Scholar: {last_error}"


def _s2_to_paper(item: Dict) -> ArxivPaper | None:
    title = (item.get("title") or "").strip()
    abstract = (item.get("abstract") or "").strip()
    if not title or not abstract:
        return None
    ext = item.get("externalIds") or {}
    arxiv = ext.get("ArXiv") or ""
    doi = ext.get("DOI")
    paper_id = arxiv or f"s2-{(item.get('paperId') or '')[:10]}"
    pdf = (item.get("openAccessPdf") or {}).get("url") or (f"https://arxiv.org/pdf/{arxiv}" if arxiv else "")
    abs_url = f"https://arxiv.org/abs/{arxiv}" if arxiv else (f"https://doi.org/{doi}" if doi else item.get("url", ""))
    return ArxivPaper(
        arxiv_id=paper_id,
        title=title,
        authors=[a.get("name", "") for a in item.get("authors", []) if a.get("name")],
        summary=abstract,
        published=item.get("publicationDate") or (str(item["year"]) if item.get("year") else ""),
        pdf_url=pdf,
        abs_url=abs_url,
        year=item.get("year"),
        venue=item.get("venue") or "",
        citation_count=item.get("citationCount"),
        tldr=(item.get("tldr") or {}).get("text"),
        doi=doi,
        sources=["Semantic Scholar"],
    )


def search_openalex(query: str, limit: int = 40) -> SourceResult:
    """OpenAlex works search (free, no key; OPENALEX_MAILTO joins the polite pool)."""
    params = {
        "search": query,
        "per-page": min(limit, 100),
        "select": "id,doi,title,publication_year,publication_date,authorships,abstract_inverted_index,"
        "primary_location,cited_by_count,best_oa_location,ids",
    }
    if os.environ.get("OPENALEX_MAILTO"):
        params["mailto"] = os.environ["OPENALEX_MAILTO"]
    try:
        resp = requests.get("https://api.openalex.org/works", params=params, headers=_UA, timeout=TIMEOUT)
        resp.raise_for_status()
        papers = [p for p in (_oa_to_paper(i) for i in resp.json().get("results", [])) if p]
        return papers, None
    except Exception as exc:
        logger.warning("openalex failed: %s", exc)
        return [], f"OpenAlex: {exc}"


def _oa_abstract(inverted: Dict | None) -> str:
    if not inverted:
        return ""
    words: Dict[int, str] = {}
    for word, positions in inverted.items():
        for pos in positions:
            words[pos] = word
    return " ".join(words[i] for i in sorted(words))


def _oa_to_paper(item: Dict) -> ArxivPaper | None:
    title = (item.get("title") or "").strip()
    abstract = _oa_abstract(item.get("abstract_inverted_index")).strip()
    if not title or not abstract:
        return None
    doi_url = item.get("doi") or ""
    doi = doi_url.replace("https://doi.org/", "") or None
    arxiv_match = re.search(r"arxiv\.org/(?:abs|pdf)/([^\s?#]+)", str((item.get("primary_location") or {}).get("landing_page_url") or ""))
    arxiv = arxiv_match.group(1).removesuffix(".pdf") if arxiv_match else (doi or "").removeprefix("10.48550/arXiv.").removeprefix("10.48550/arxiv.") if doi and "10.48550" in doi else ""
    oa_id = (item.get("id") or "").rsplit("/", 1)[-1]
    paper_id = arxiv or f"oa-{oa_id}"
    best = item.get("best_oa_location") or {}
    primary = item.get("primary_location") or {}
    source = (primary.get("source") or {}).get("display_name") or ""
    return ArxivPaper(
        arxiv_id=paper_id,
        title=title,
        authors=[
            (a.get("author") or {}).get("display_name", "")
            for a in item.get("authorships", [])
            if (a.get("author") or {}).get("display_name")
        ],
        summary=abstract,
        published=item.get("publication_date") or (str(item["publication_year"]) if item.get("publication_year") else ""),
        pdf_url=best.get("pdf_url") or (f"https://arxiv.org/pdf/{arxiv}" if arxiv else ""),
        abs_url=f"https://arxiv.org/abs/{arxiv}" if arxiv else (doi_url or primary.get("landing_page_url") or ""),
        year=item.get("publication_year"),
        venue=source,
        citation_count=item.get("cited_by_count"),
        doi=doi,
        sources=["OpenAlex"],
    )


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", title.lower())


def merge_papers(groups: List[List[ArxivPaper]]) -> List[ArxivPaper]:
    """Combine results from several sources, deduplicating by arXiv id, DOI, then title.

    The first record seen wins; later duplicates only fill in missing fields (TL;DR,
    citations, venue, DOI, PDF) and add their source name.
    """
    by_key: Dict[str, ArxivPaper] = {}
    order: List[ArxivPaper] = []

    def keys(p: ArxivPaper) -> List[str]:
        out = []
        if re.match(r"^\d{4}\.\d{4,5}|^[a-z-]+(\.[A-Z]{2})?/\d{7}", p.arxiv_id):
            out.append("arxiv:" + _strip_version(p.arxiv_id))
        if p.doi:
            out.append("doi:" + p.doi.lower())
        out.append("title:" + _title_key(p.title))
        return out

    for group in groups:
        for paper in group:
            existing = next((by_key[k] for k in keys(paper) if k in by_key), None)
            if existing is None:
                order.append(paper)
                existing = paper
            else:
                for field in ("tldr", "venue", "doi", "citation_count", "year"):
                    if not getattr(existing, field) and getattr(paper, field):
                        setattr(existing, field, getattr(paper, field))
                if not existing.pdf_url and paper.pdf_url:
                    existing.pdf_url = paper.pdf_url
                for src in paper.sources:
                    if src not in existing.sources:
                        existing.sources.append(src)
            for k in keys(existing) + keys(paper):
                by_key.setdefault(k, existing)
    return order

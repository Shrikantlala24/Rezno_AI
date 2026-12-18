import logging
import re
from typing import Any, Dict, List

import s2

logger = logging.getLogger(__name__)

_FIELDS = (
    "citations.title,citations.year,citations.authors,citations.externalIds,"
    "references.title,references.year,references.authors,references.externalIds"
)


def _parse_item(item: Dict) -> Dict[str, Any]:
    ext_ids = item.get("externalIds") or {}
    # Only a real arXiv id is useful; Semantic Scholar's own hash is not.
    item_arxiv = ext_ids.get("ArXiv") or ext_ids.get("arXiv") or ""
    authors = [a.get("name", "") for a in item.get("authors", []) if a.get("name")]
    return {
        "arxiv_id": item_arxiv,
        "title": item.get("title") or "Untitled",
        "authors": authors,
        "year": str(item.get("year") or ""),
        "raw": item,
    }


def get_citations(arxiv_id: str) -> Dict[str, List[Dict[str, Any]]]:
    """References (backward) and citations (forward) for one arXiv paper, via Semantic Scholar.

    One call to GET /paper/ARXIV:{id} with nested fields returns both lists. Retries, the API key and
    caching live in `s2`. Raises `s2.S2Error` when the lookup still fails.

    Returns:
        {"references": [...], "citations": [...]}
    """
    clean_id = re.sub(r"v\d+$", "", arxiv_id)
    try:
        data = s2.get(f"/paper/ARXIV:{clean_id}", {"fields": _FIELDS})
    except s2.S2Error as exc:
        logger.warning("Semantic Scholar lookup failed for ARXIV:%s: %s", clean_id, exc)
        raise
    return {
        "references": [_parse_item(r) for r in data.get("references", []) if r and r.get("title")],
        "citations": [_parse_item(c) for c in data.get("citations", []) if c and c.get("title")],
    }

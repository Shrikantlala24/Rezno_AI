"""Convert pipeline objects into the plain JSON shapes the frontend renders."""

import time
import uuid
from typing import Any

from models import RankedPaper


def paper_to_ui(paper: RankedPaper) -> dict[str, Any]:
    authors = list(paper.authors or [])
    author_line = ", ".join(authors[:5]) + (" et al." if len(authors) > 5 else "")
    return {
        "arxiv_id": paper.arxiv_id,
        "title": paper.title,
        "authors": authors,
        "author_line": author_line,
        "summary": paper.summary,
        "published": (paper.published or "")[:10],
        "pdf_url": paper.pdf_url or "",
        "abs_url": paper.abs_url or "",
        "primary_category": paper.primary_category or "",
        "relevance_score": float(paper.relevance_score or 0.0),
        "status": paper.status or "unreviewed",
        "note": paper.note or "",
        "year": paper.year,
        "venue": paper.venue or "",
        "citation_count": paper.citation_count,
        "tldr": paper.tldr or "",
        "doi": paper.doi or "",
        "sources": list(paper.sources or []),
    }


def claims_to_ui(synthesis: Any) -> list[dict[str, str]]:
    return [
        {
            "claim": c.claim,
            "arxiv_id": c.arxiv_id,
            "supporting_sentence": c.supporting_sentence,
        }
        for c in (getattr(synthesis, "claims", None) or [])
    ]


def run_to_ui(query: str, result: Any) -> dict[str, Any]:
    """Flatten a `PipelineResult` into the workspace run the UI stores."""
    papers = [paper_to_ui(p) for p in result.papers]
    by_id = {p["arxiv_id"]: p for p in papers}

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    if result.graph:
        for node in result.graph.nodes:
            is_paper = node.type == "paper"
            paper = by_id.get(node.id, {})
            abs_url = paper.get("abs_url") or (
                f"https://arxiv.org/abs/{node.id}" if is_paper else ""
            )
            nodes.append(
                {
                    "id": node.id,
                    "label": node.label or node.id,
                    "type": "paper" if is_paper else "concept",
                    "pdf_url": paper.get("pdf_url", ""),
                    "abs_url": abs_url,
                }
            )
        for index, edge in enumerate(result.graph.edges):
            edges.append(
                {
                    "id": f"e{index}",
                    "source": edge.source,
                    "target": edge.target,
                    "type": "SIMILAR_TO" if edge.type == "SIMILAR_TO" else "MENTIONS",
                }
            )

    return {
        "id": f"run_{int(time.time() * 1000)}_{uuid.uuid4().hex[:4]}",
        "query": query,
        "timestamp": time.strftime("%H:%M:%S"),
        "search_status": result.search_status or "success",
        "search_error": result.search_error or "",
        "papers": papers,
        "nodes": nodes,
        "edges": edges,
        "concepts": result.concepts,
        "citation_ids": list(result.synthesis.citations) if result.synthesis else [],
    }


def artifact_to_ui(artifact: dict[str, Any]) -> dict[str, Any]:
    """Flatten a stored paper-table artifact into the run shape the UI renders."""
    papers = [paper_to_ui(RankedPaper(**p)) for p in artifact["papers"]]
    by_id = {p["arxiv_id"]: p for p in papers}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    graph = artifact.get("graph")
    if graph:
        for node in graph["nodes"]:
            is_paper = node["type"] == "paper"
            paper = by_id.get(node["id"], {})
            nodes.append(
                {
                    "id": node["id"],
                    "label": node["label"] or node["id"],
                    "type": "paper" if is_paper else "concept",
                    "pdf_url": paper.get("pdf_url", ""),
                    "abs_url": paper.get("abs_url", ""),
                }
            )
        for index, edge in enumerate(graph["edges"]):
            edges.append(
                {
                    "id": f"e{index}",
                    "source": edge["source"],
                    "target": edge["target"],
                    "type": "SIMILAR_TO" if edge["type"] == "SIMILAR_TO" else "MENTIONS",
                }
            )
    concepts: dict[str, None] = {}
    for insight in artifact.get("insights") or []:
        for c in insight["concepts"]:
            concepts.setdefault(c, None)
    synthesis = artifact.get("synthesis")
    return {
        "id": artifact["id"],
        "query": artifact.get("query", ""),
        "timestamp": artifact.get("timestamp", ""),
        "search_status": artifact.get("search_status", "success"),
        "search_error": artifact.get("search_error", ""),
        "papers": papers,
        "nodes": nodes,
        "edges": edges,
        "concepts": list(concepts),
        "citation_ids": list(synthesis["citations"]) if synthesis else [],
        "source_counts": artifact.get("source_counts", {}),
    }

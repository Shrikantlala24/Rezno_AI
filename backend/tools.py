"""The tools the research agent can call.

Each tool is plain Python. The model picks tools from their docstrings, so the docstrings
are written for the model: what the tool does, when to use it, and when not to.

Tools return SHORT text to the model (ids, titles, one-line TL;DRs) and push the full
result to the browser through `emit` as an artifact. That is how context stays small.
"""

import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Any, Callable, List, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.types import interrupt

import artifacts
from citations import get_citations as s2_citations
from graph import build_graph as make_graph
from models import Insight, RankedPaper
from rank import rank
from search import search as arxiv_search
from serialize import artifact_to_ui
from sources import merge_papers, search_openalex, search_semantic_scholar
from synthesize import analyze_research
from web_search import web_search as run_web_search

logger = logging.getLogger(__name__)

Source = Literal["arxiv", "semantic_scholar", "openalex"]


def _ctx(config: RunnableConfig) -> tuple[str, Callable[[dict], None], dict, dict]:
    c = config.get("configurable", {})
    return c["thread_id"], c.get("emit") or (lambda e: None), c.get("settings", {}), c


def _card(emit: Callable[[dict], None], call_id: str, label: str, detail: str, **extra: Any) -> None:
    emit({"type": "tool", "id": call_id, "status": "done", "label": label, "detail": detail, **extra})


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()


def _row(p: RankedPaper) -> str:
    gist = (p.tldr or p.summary)[:170].replace("\n", " ")
    return f"{p.arxiv_id} | {p.year or '?'} | {p.title[:110]} | {gist} | score {p.relevance_score:.2f}"


def _find_table(thread_id: str, artifact_id: str | None) -> dict | None:
    art = artifacts.get(artifact_id) if artifact_id else None
    if art and art["kind"] == "paper_table":
        return art
    return artifacts.latest_table(thread_id)


@tool
def search_papers(
    query: str,
    sources: list[Source] | None = None,
    config: RunnableConfig = None,  # type: ignore[assignment]
    tool_call_id: Annotated[str, InjectedToolCallId] = "",
) -> str:
    """Search scholarly databases for papers on a topic, in parallel, then merge, remove
    duplicates and rank them by relevance. Creates a paper table the user can open.

    Use this when the user asks about a NEW topic or wants more papers. Write a precise
    keyword query (3-8 words, no full questions). If the first results look off-topic, call
    it again with different wording. Do NOT use it for follow-up questions about papers you
    already have; use read_paper or analyze_papers on the existing table instead.

    Args:
        query: Keyword search, e.g. "efficient LLM tool calling". arXiv syntax such as
            'all:"tool calling" AND cat:cs.CL' also works.
        sources: Any of "arxiv", "semantic_scholar", "openalex". Leave empty for all three.
    """
    thread_id, emit, settings, _ = _ctx(config)
    allowed = settings.get("sources") or ["arxiv", "semantic_scholar", "openalex"]
    wanted = [s for s in (sources or allowed) if s in allowed] or list(allowed)
    limit = max(10, min(int(settings.get("per_query", 40)), 100))
    keep = max(int(settings.get("top_k", 20)), 5)
    emit({"type": "progress", "line": f"Searching {len(wanted)} sources for “{query}”"})

    def run_arxiv():
        res = arxiv_search([query], per_query=limit)
        return res.papers, (f"arXiv: {res.errors[0]}" if res.errors else None)

    jobs = {
        "arXiv": run_arxiv,
        "Semantic Scholar": lambda: search_semantic_scholar(query, limit),
        "OpenAlex": lambda: search_openalex(query, limit),
    }
    names = {"arxiv": "arXiv", "semantic_scholar": "Semantic Scholar", "openalex": "OpenAlex"}
    active = {names[s]: jobs[names[s]] for s in wanted}
    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        futures = {name: pool.submit(fn) for name, fn in active.items()}
        results = {name: fut.result() for name, fut in futures.items()}

    counts = {name: len(papers) for name, (papers, _) in results.items()}
    errors = [err for _, err in results.values() if err]
    emit({"type": "progress", "line": f"Merging {sum(counts.values())} results and ranking"})
    merged = merge_papers([papers for papers, _ in results.values()])
    ranked = rank(merged, query, top_k=keep)

    status = (
        "no_results" if not ranked and not errors
        else "search_error" if not ranked
        else "partial_results" if errors else "success"
    )
    art = {
        "id": artifacts.new_id("tbl"),
        "kind": "paper_table",
        "query": query,
        "papers": [p.model_dump() for p in ranked],
        "insights": [],
        "graph": None,
        "synthesis": None,
        "source_counts": counts,
        "search_status": status,
        "search_error": "; ".join(errors),
        "timestamp": time.strftime("%H:%M:%S"),
    }
    artifacts.save(thread_id, art)
    emit({"type": "artifact", "artifact": artifact_to_ui(art)})
    breakdown = "\n".join(
        f"{name}: " + (f"failed ({next((e.split(': ', 1)[1] for e in errors if e.startswith(name + ':')), 'error')})" if n == 0 and any(e.startswith(name + ":") for e in errors) else f"{n} papers")
        for name, n in counts.items()
    )
    _card(
        emit, tool_call_id, "Searched papers", f"{len(ranked)} papers",
        count=len(ranked), artifact_id=art["id"], query=query, sources=counts,
        output=f"query: {query}\n{breakdown}\nmerged {sum(counts.values())} results, kept the top {len(ranked)} by similarity",
    )

    head = f"artifact_id: {art['id']}\nfound: " + ", ".join(f"{n} {c}" for n, c in counts.items())
    if errors:
        head += "\nsource problems: " + "; ".join(errors)
    if not ranked:
        return head + "\nNo papers found. Try different keywords."
    rows = "\n".join(_row(p) for p in ranked[:12])
    return f"{head}\nshowing top {min(12, len(ranked))} of {len(ranked)} (id | year | title | tl;dr | score):\n{rows}"


@tool
def read_paper(
    paper_id: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """Get the full abstract, TL;DR, authors, venue and links of one paper that is already
    in a paper table. Use it when you need detail about a specific paper to answer a
    follow-up. It does not search; paper_id must be an id from an earlier search_papers result."""
    thread_id, emit, _, _ = _ctx(config)
    for art in reversed(artifacts.for_thread(thread_id)):
        for raw in art.get("papers", []):
            if raw["arxiv_id"].startswith(paper_id.strip()) or paper_id.strip().startswith(raw["arxiv_id"]):
                p = RankedPaper(**raw)
                _card(emit, tool_call_id, "Read paper", p.title[:70], artifact_id=art["id"], output=f"{p.title}\n{p.arxiv_id} · {p.year}")
                return (
                    f"{p.title}\nid: {p.arxiv_id} | year: {p.year} | venue: {p.venue} | "
                    f"citations: {p.citation_count}\nauthors: {', '.join(p.authors[:8])}\n"
                    f"links: {p.abs_url} {p.pdf_url}\ntl;dr: {p.tldr or '(none)'}\nabstract: {p.summary}"
                )
    return f"No paper with id {paper_id!r} in this conversation. Use an id from search_papers results."


def _verify(claims: list, papers: list[RankedPaper]) -> list[dict]:
    """A claim only counts as verified when its quote really appears in that paper's abstract."""
    by_id = {p.arxiv_id: _norm(p.summary) for p in papers}
    out = []
    for c in claims:
        quote = _norm(c.supporting_sentence)
        out.append(
            {
                "claim": c.claim,
                "arxiv_id": c.arxiv_id,
                "supporting_sentence": c.supporting_sentence,
                "verified": bool(quote) and quote in by_id.get(c.arxiv_id, ""),
            }
        )
    return out


def _analyze(art: dict, question: str, top_n: int, settings: dict) -> list[dict]:
    papers = [RankedPaper(**p) for p in art["papers"]]
    synthesis, insights = analyze_research(
        question or art["query"], papers, top_n=top_n,
        response_length=settings.get("response_length", "standard"),
    )
    art["synthesis"] = synthesis.model_dump()
    art["insights"] = [i.model_dump() for i in insights]
    art["claims"] = _verify(synthesis.claims, papers)
    return art["claims"]


@tool
def analyze_papers(
    artifact_id: str,
    question: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """Read the top papers of a paper table and extract a grounded summary plus claims, each
    with a supporting quote that is checked against the paper's text. Also extracts key
    concepts for the concept graph.

    Use it after search_papers when the user wants an answer or a synthesis, or for a
    follow-up that needs evidence from the loaded papers. Only claims marked verified=true
    may be presented as quoted evidence.

    Args:
        artifact_id: The table's id from search_papers. Empty means the latest table.
        question: What the user wants to know, in one sentence.
    """
    thread_id, emit, settings, cfg = _ctx(config)
    art = _find_table(thread_id, artifact_id)
    if not art:
        return "There is no paper table yet. Call search_papers first."
    emit({"type": "progress", "line": "Reading the top papers and checking quotes"})
    claims = _analyze(art, question, 8, settings)
    artifacts.save(thread_id, art)
    emit({"type": "artifact", "artifact": artifact_to_ui(art)})
    verified = [c for c in claims if c["verified"]]
    cfg.setdefault("claims", []).extend(
        {k: c[k] for k in ("claim", "arxiv_id", "supporting_sentence")} for c in verified
    )
    lines = [
        f"- [{c['arxiv_id']}] {c['claim']} (quote: \"{c['supporting_sentence']}\") "
        + ("VERIFIED" if c["verified"] else "UNVERIFIED, do not quote")
        for c in claims
    ]
    short = "\n".join(f"{'✓' if c['verified'] else '✗'} [{c['arxiv_id']}] {c['claim'][:110]}" for c in claims)
    _card(
        emit, tool_call_id, "Analyzed papers", f"{len(verified)}/{len(claims)} claims verified",
        artifact_id=art["id"], output=short or "No claims extracted.",
    )
    return f"SUMMARY: {art['synthesis']['summary']}\nCLAIMS:\n" + "\n".join(lines)


@tool
def build_graph(
    artifact_id: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """Build the concept graph for a paper table: papers, the concepts they discuss, and
    which papers are similar to each other. The user opens it in the Graph view.

    Use it when the user asks how papers or ideas relate, wants a map or overview of the
    field, or after analyzing a fresh search. Skip it for narrow factual questions.

    Args:
        artifact_id: The table's id from search_papers. Empty means the latest table.
    """
    thread_id, emit, settings, _ = _ctx(config)
    art = _find_table(thread_id, artifact_id)
    if not art:
        return "There is no paper table yet. Call search_papers first."
    emit({"type": "progress", "line": "Building the concept graph"})
    if not art.get("insights"):
        _analyze(art, art["query"], 8, settings)
    papers = [RankedPaper(**p) for p in art["papers"]]
    graph = make_graph(papers, [Insight(**i) for i in art["insights"]])
    art["graph"] = graph.model_dump()
    artifacts.save(thread_id, art)
    emit({"type": "artifact", "artifact": artifact_to_ui(art)})
    concepts = [n.label for n in graph.nodes if n.type == "concept"]
    _card(
        emit, tool_call_id, "Built concept graph", f"{len(graph.nodes)} nodes, {len(graph.edges)} edges",
        artifact_id=art["id"], view="graph",
        output=f"{len(graph.nodes)} nodes, {len(graph.edges)} edges\nconcepts: {', '.join(concepts[:12])}",
    )
    return f"Graph built ({len(graph.nodes)} nodes, {len(graph.edges)} edges). Concepts: {', '.join(concepts[:20])}"


@tool
def get_citations(
    paper_id: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """List what one paper cites (references) and which papers cite it, from Semantic
    Scholar. Use it to trace a paper's background or follow-up work. Works for arXiv ids only."""
    _, emit, _, _ = _ctx(config)
    try:
        data = s2_citations(paper_id)
    except Exception as exc:
        _card(emit, tool_call_id, "Looked up citations", "unavailable")
        return f"Citation lookup failed ({exc.__class__.__name__}). Semantic Scholar may be rate limited."
    refs, cites = data["references"], data["citations"]
    _card(
        emit, tool_call_id, "Looked up citations", f"{len(refs)} references, {len(cites)} citing",
        output="\n".join(f"- {i['title'][:90]} ({i['year']})" for i in (refs[:3] + cites[:3])) or "No citation data.",
    )

    def fmt(items: list) -> str:
        return "\n".join(f"- {i['title']} ({i['year']}) {i['arxiv_id']}" for i in items[:8]) or "(none)"

    return f"REFERENCES ({len(refs)}):\n{fmt(refs)}\nCITED BY ({len(cites)}):\n{fmt(cites)}"


@tool
def web_search(
    query: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """Search the live web. Use only for questions the paper tools cannot answer, such as
    news, products or general knowledge. The user is asked for permission first; if they
    decline, answer without it. Never use it to look for academic papers."""
    _, emit, settings, cfg = _ctx(config)
    provider = "Tavily" if os.environ.get("TAVILY_API_KEY") else "DuckDuckGo"
    if not settings.get("allow_web"):
        decision = interrupt({"tool": "Live web search", "provider": provider, "query": query})
        if decision == "deny":
            _card(emit, tool_call_id, "Web search", "declined")
            return "The user declined the web search. Answer without it and say that you did."
    emit({"type": "progress", "line": "Searching the web"})
    results = run_web_search([query], search_depth="advanced")
    snippets: List[str] = []
    for item in results or []:
        if item.get("answer"):
            snippets.append(f"Summary: {item['answer']}")
        for r in item.get("results", [])[:4]:
            snippets.append(f"- {r.get('title')} ({r.get('url')}): {(r.get('content') or '')[:300]}")
    cfg.setdefault("flags", {})["used_web"] = True
    _card(
        emit, tool_call_id, "Searched the web", f"{len(snippets)} results via {provider}",
        output=f"query: {query}\n" + "\n".join(x[:140] for x in snippets[:5]),
    )
    return "\n".join(snippets) or "No web results."


TOOLS = [search_papers, read_paper, analyze_papers, build_graph, get_citations, web_search]

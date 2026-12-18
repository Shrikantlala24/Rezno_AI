"""The tools the research agent can call.

Each tool is plain Python. The model picks tools from their docstrings, so the docstrings
are written for the model: what the tool does, when to use it, and when not to.

Tools return SHORT text to the model (ids, titles, one-line TL;DRs) and push the full
result to the browser through `emit` as an artifact. That is how context stays small.
"""

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Any, Callable, Literal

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
from web_search import crawl as tavily_crawl
from web_search import extract as tavily_extract
from web_search import provider as web_provider
from web_search import search as tavily_search

logger = logging.getLogger(__name__)

Source = Literal["arxiv", "semantic_scholar", "openalex"]


def _ctx(config: RunnableConfig) -> tuple[str, Callable[[dict], None], dict, dict]:
    c = config.get("configurable", {})
    return c["thread_id"], c.get("emit") or (lambda e: None), c.get("settings", {}), c


def _card(emit: Callable[[dict], None], call_id: str, label: str, detail: str, **extra: Any) -> None:
    emit({"type": "tool", "id": call_id, "status": "done", "label": label, "detail": detail, **extra})


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()


MAX_SEARCHES_PER_TURN = 4
_FIELD_SYNTAX = re.compile(r"\b(all|ti|abs|au|cat|co|jr|rn|id):|\b(AND|OR|ANDNOT)\b")


def _plain_query(query: str) -> str:
    """Quoted phrases joined by AND made the databases return fewer relevant papers (benchmark finding),
    so strip quotes unless the query deliberately uses arXiv field syntax or boolean operators."""
    if _FIELD_SYNTAX.search(query):
        return query.strip()
    return " ".join(query.replace('"', " ").replace("\u201c", " ").replace("\u201d", " ").split())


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
    thread_id, emit, settings, cfg = _ctx(config)
    query = _plain_query(query)
    searched: dict = cfg.get("search_seen") if cfg.get("search_seen") is not None else {}
    qkey = _norm(query)
    if qkey in searched:
        _card(emit, tool_call_id, "Searched papers", "repeat skipped", artifact_id=searched[qkey])
        return f"You already ran this search in this turn (artifact_id: {searched[qkey]}). Use those results or change the query."
    if len(searched) >= MAX_SEARCHES_PER_TURN:
        _card(emit, tool_call_id, "Searched papers", "budget reached")
        return f"Search budget for this turn ({MAX_SEARCHES_PER_TURN}) is used up. Work with the tables you already have."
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
    searched[qkey] = art["id"]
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


MAX_WEB_CALLS_PER_TURN = 6


def _web_gate(
    config: RunnableConfig, emit: Callable[[dict], None], call_id: str, tool_label: str, subject: str,
    dedupe_key: str, card_label: str,
) -> str | None:
    """Shared checks for the three web tools. Returns text to hand back to the model if the call must
    not run (repeat, over budget, or the user said no); returns None when it may proceed."""
    _, _, settings, cfg = _ctx(config)
    seen: set = cfg.setdefault("web_seen", set())
    if dedupe_key in seen:
        _card(emit, call_id, card_label, "repeat skipped")
        return "You already ran this exact web call in this turn; its results are in your context. Use them or answer now."
    if len(seen) >= MAX_WEB_CALLS_PER_TURN:
        _card(emit, call_id, card_label, "budget reached")
        return f"Web call budget for this turn ({MAX_WEB_CALLS_PER_TURN}) is used up. Answer from what you have."
    if not settings.get("allow_web"):
        decision = interrupt({"tool": tool_label, "provider": web_provider(), "query": subject})
        if decision == "deny":
            _card(emit, call_id, card_label, "declined")
            return "The user declined this web call. Answer without it and say that you did."
    seen.add(dedupe_key)
    cfg.setdefault("flags", {})["used_web"] = True
    return None


def _credits(res: dict) -> str:
    c = (res.get("usage") or {}).get("credits")
    return f" · {c} credits" if c else ""


@tool
def web_search(
    query: str,
    topic: Literal["general", "news"] = "general",
    max_results: int = 5,
    time_range: Literal["day", "week", "month", "year"] | None = None,
    config: RunnableConfig = None,  # type: ignore[assignment]
    tool_call_id: Annotated[str, InjectedToolCallId] = "",
) -> str:
    """Search the live web (Tavily). Use for questions papers cannot answer: news, products, people,
    documentation, anything recent or non-academic. Never use it to look for academic papers; use
    search_papers for that. Write a short plain keyword query, not a full sentence with quotes.
    The user is asked for permission first. If it returns no results, do NOT repeat it: rephrase once
    or answer without it.

    Args:
        query: What to look for, in a few plain words.
        topic: "news" for recent events, otherwise "general".
        max_results: 1 to 10.
        time_range: Limit to the last "day", "week", "month" or "year" when recency matters.
    """
    _, emit, _, _ = _ctx(config)
    blocked = _web_gate(config, emit, tool_call_id, "Live web search", query, f"search:{query.strip().lower()}", "Web search")
    if blocked:
        return blocked
    emit({"type": "progress", "line": f"Searching the web for “{query}”"})
    res = tavily_search(query, max_results=max_results, topic=topic, time_range=time_range)
    rows = [f"[{i}] {r['title']}\n    {r['url']}\n    {r['content']}" for i, r in enumerate(res["results"], 1)]
    note = f"\nnote: {res['error']}" if res.get("error") else ""
    _card(
        emit, tool_call_id, "Searched the web", f"{len(rows)} results via {res['provider']}{_credits(res)}",
        output=f"query: {query}\n" + ("\n".join(r["title"][:90] + "  " + r["url"][:70] for r in res["results"]) or "NO RESULTS") + note,
    )
    if not rows:
        return "NO RESULTS. Do not repeat this search. Rephrase once with different plain keywords, or answer without the web." + note
    return "\n".join(rows) + note


@tool
def extract_webpages(
    urls: list[str],
    focus: str | None = None,
    config: RunnableConfig = None,  # type: ignore[assignment]
    tool_call_id: Annotated[str, InjectedToolCallId] = "",
) -> str:
    """Read the full text of specific web pages (Tavily extract). Use after web_search when a result
    looks relevant but its snippet is too short, or when the user gives you a URL to read. Up to 5
    URLs per call. Pass `focus` (what you are looking for) to get the most relevant parts. Do not
    use it for arXiv or paper pages that search_papers and read_paper already cover.

    Args:
        urls: Pages to read, full http(s) URLs.
        focus: Optional: the question or topic to pull out of the pages.
    """
    _, emit, _, _ = _ctx(config)
    urls = [u for u in urls if u.startswith(("http://", "https://"))][:5]
    if not urls:
        return "No valid http(s) URLs were given."
    blocked = _web_gate(config, emit, tool_call_id, "Web page extract", ", ".join(urls), "extract:" + "|".join(sorted(urls)), "Read web pages")
    if blocked:
        return blocked
    emit({"type": "progress", "line": f"Reading {len(urls)} web page{'s' if len(urls) != 1 else ''}"})
    res = tavily_extract(urls, query=focus)
    parts = [f"URL: {r['url']} ({r['chars']} characters)\n{r['content']}" for r in res["results"]]
    failed = res.get("failed") or []
    note = (f"\ncould not read: {', '.join(failed)}" if failed else "") + (f"\nnote: {res['error']}" if res.get("error") else "")
    _card(
        emit, tool_call_id, "Read web pages", f"{len(parts)} of {len(urls)} pages{_credits(res)}",
        output="\n".join(f"{r['url'][:90]}  {r['chars']} chars" for r in res["results"]) + note or "NO CONTENT",
    )
    if not parts:
        return "NO CONTENT could be read." + note
    return "\n\n".join(parts) + note


@tool
def crawl_website(
    url: str,
    instructions: str | None = None,
    limit: int = 8,
    max_depth: int = 2,
    config: RunnableConfig = None,  # type: ignore[assignment]
    tool_call_id: Annotated[str, InjectedToolCallId] = "",
) -> str:
    """Explore a website by following its links from a start page (Tavily crawl). Use only when one
    page is not enough: documentation sites, a lab or project site, a repository's docs. It is slower
    and costs more than web_search or extract_webpages, so prefer those first. Returns short excerpts
    of each page found; use extract_webpages on a specific page to read it in full.

    Args:
        url: The start page (full http(s) URL).
        instructions: Optional plain-language goal, e.g. "find the API reference". If it returns
            nothing, retry once without it.
        limit: Maximum pages to read (1 to 20).
        max_depth: How many link-hops from the start page (1 to 3).
    """
    _, emit, _, _ = _ctx(config)
    if not url.startswith(("http://", "https://")):
        return "The URL must start with http:// or https://."
    blocked = _web_gate(config, emit, tool_call_id, "Site crawl", url, f"crawl:{url}|{instructions or ''}", "Crawl site")
    if blocked:
        return blocked
    emit({"type": "progress", "line": f"Crawling {url}"})
    res = tavily_crawl(url, instructions=instructions, limit=limit, max_depth=max_depth)
    pages = res["results"]
    note = f"\nnote: {res['error']}" if res.get("error") else ""
    _card(
        emit, tool_call_id, "Crawled site", f"{len(pages)} pages{_credits(res)}",
        output=f"start: {url}\n" + ("\n".join(p["url"][:100] for p in pages) or "NO PAGES") + note,
    )
    if not pages:
        return "NO PAGES found. Retry once without `instructions` or with a different start URL, or answer without it." + note
    return "\n\n".join(f"URL: {p['url']}\n{p['content']}" for p in pages) + note


TOOLS = [search_papers, read_paper, analyze_papers, build_graph, get_citations, web_search, extract_webpages, crawl_website]

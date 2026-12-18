"""FastAPI server: the HTTP surface over the research pipeline.

The server is stateless. The browser owns the conversation and the research runs
and sends whatever context a turn needs (history, active papers, settings).

Run from this directory:  uvicorn server:app --reload --port 8000
"""

import asyncio
import json
import logging
import os
from typing import Any, AsyncIterator, Callable, Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import PlainTextResponse, StreamingResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import artifacts  # noqa: E402
from bibtex import generate_bibtex  # noqa: E402
from citations import get_citations  # noqa: E402
from models import ChatMessage, RankedPaper  # noqa: E402
from pipeline import run_pipeline  # noqa: E402
from route import route  # noqa: E402
from serialize import claims_to_ui, run_to_ui  # noqa: E402
from synthesize import follow_up, follow_up_general  # noqa: E402

logger = logging.getLogger("rezno.api")

app = FastAPI(title="Rezno API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

ResponseLength = Literal["brief", "standard", "detailed"]


class Settings(BaseModel):
    per_query: int = Field(10, ge=1, le=200)
    top_k: int = Field(5, ge=1, le=100)
    num_queries: int = Field(4, ge=1, le=8)
    response_length: ResponseLength = "standard"


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class PaperIn(BaseModel):
    arxiv_id: str
    title: str = ""
    authors: list[str] = Field(default_factory=list)
    summary: str = ""
    published: str = ""
    pdf_url: str = ""
    abs_url: str = ""
    primary_category: str = ""
    relevance_score: float = 0.0
    status: Literal["unreviewed", "keep", "maybe", "skip"] = "unreviewed"
    note: str = ""

    def to_ranked(self) -> RankedPaper:
        return RankedPaper(
            **self.model_dump(),
            categories=[self.primary_category] if self.primary_category else [],
        )


Intent = Literal["new_search", "follow_up_grounded", "follow_up_general"]


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    # Skip the router when the client already knows the intent (e.g. after an approval).
    force_intent: Intent | None = None
    # Live web search leaves the retrieved papers, so it needs the user's consent.
    allow_web: bool = False
    history: list[HistoryMessage] = Field(default_factory=list)
    papers: list[PaperIn] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    settings: Settings = Field(default_factory=Settings)


class BibtexRequest(BaseModel):
    papers: list[PaperIn]


Progress = Callable[[str], None]


def execute_turn(req: ChatRequest, on_progress: Progress) -> dict[str, Any]:
    """Route the question and run the matching backend call (blocking)."""
    history = [ChatMessage(role=m.role, content=m.content) for m in req.history]
    papers = [p.to_ranked() for p in req.papers]
    s = req.settings

    if req.force_intent:
        intent, is_fallback = req.force_intent, False
    else:
        intent, is_fallback = route(req.question, papers, history)
    on_progress(f"Route: {intent.replace('_', ' ')}{' · fallback' if is_fallback else ''}")

    if intent == "new_search":
        result = run_pipeline(
            req.question,
            top_k=s.top_k,
            per_query=s.per_query,
            num_queries=s.num_queries,
            response_length=s.response_length,
            on_progress=on_progress,
        )
        summary = (result.synthesis.summary if result.synthesis else "").strip()
        return {
            "intent": intent,
            "content": summary or "Search temporarily failed.",
            "claims": claims_to_ui(result.synthesis),
            "is_unsourced": len(result.papers) == 0,
            "is_fallback": False,
            "response_length": s.response_length,
            "run": run_to_ui(req.question, result),
        }

    if intent == "follow_up_grounded":
        on_progress("Answering from papers already in context — no new search")
        synthesis = follow_up(
            req.question,
            history,
            papers,
            req.concepts,
            top_n=s.top_k,
            response_length=s.response_length,
        )
        return {
            "intent": intent,
            "content": synthesis.summary or "",
            "claims": claims_to_ui(synthesis),
            "is_unsourced": False,
            "is_fallback": False,
            "response_length": s.response_length,
            "run": None,
        }

    if not req.allow_web:
        return {
            "intent": "follow_up_general",
            "content": "",
            "claims": [],
            "is_unsourced": True,
            "is_fallback": bool(is_fallback),
            "response_length": s.response_length,
            "run": None,
            "approval": {
                "tool": "Live web search",
                "provider": "Tavily" if os.environ.get("TAVILY_API_KEY") else "DuckDuckGo",
                "query": req.question,
            },
        }

    on_progress("Answering using live web search — not from retrieved papers")
    answer = follow_up_general(req.question, history)
    return {
        "intent": "follow_up_general",
        "content": answer or "",
        "claims": [],
        "is_unsourced": True,
        "is_fallback": bool(is_fallback),
        "response_length": s.response_length,
        "run": None,
    }


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _chat_stream(req: ChatRequest) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, Any] | None] = asyncio.Queue()

    def emit(event: str, data: Any) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def worker() -> None:
        try:
            result = execute_turn(req, lambda line: emit("progress", {"line": line}))
            emit("result", result)
        except Exception as exc:  # surfaced to the UI as an error message
            logger.exception("chat turn failed")
            emit("error", {"detail": f"{exc.__class__.__name__}: {exc}"})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    loop.run_in_executor(None, worker)
    while (item := await queue.get()) is not None:
        yield _sse(*item)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    """Stream one research turn as Server-Sent Events: progress*, then result | error."""
    return StreamingResponse(
        _chat_stream(req),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/citations/{arxiv_id:path}")
def citations(arxiv_id: str) -> list[dict[str, str]]:
    """References and citing papers for one arXiv id, via Semantic Scholar."""
    try:
        data = get_citations(arxiv_id) or {}
    except Exception as exc:
        logger.exception("citation lookup failed")
        raise HTTPException(502, f"Citation lookup failed: {exc}") from exc
    out: list[dict[str, str]] = []
    for kind, key in (("reference", "references"), ("citing", "citations")):
        for entry in data.get(key) or []:
            authors = [str(a) for a in (entry.get("authors") or [])]
            out.append(
                {
                    "kind": kind,
                    "title": str(entry.get("title") or ""),
                    "year": str(entry.get("year") or ""),
                    "authors": ", ".join(authors[:3]),
                    "arxiv_id": str(entry.get("arxiv_id") or ""),
                }
            )
    return out


@app.post("/api/bibtex", response_class=PlainTextResponse)
def bibtex(req: BibtexRequest) -> str:
    return generate_bibtex([p.to_ranked() for p in req.papers])


# --------------------------------------------------------------------------------------
# Agent endpoint: a tool-calling loop (LangGraph) with threads saved on the server.
# --------------------------------------------------------------------------------------


class AgentSettings(BaseModel):
    per_query: int = Field(40, ge=1, le=200)
    top_k: int = Field(20, ge=1, le=100)
    response_length: ResponseLength = "standard"
    allow_web: bool = False
    sources: list[Literal["arxiv", "semantic_scholar", "openalex"]] = Field(
        default_factory=lambda: ["arxiv", "semantic_scholar", "openalex"], min_length=1
    )


class AgentRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=64)
    # Either a new question, or the user's answer to an approval the agent asked for.
    question: str | None = None
    resume: Literal["allow", "always", "deny"] | None = None
    settings: AgentSettings = Field(default_factory=AgentSettings)


_TOOL_LABELS = {
    "search_papers": "Searching papers",
    "read_paper": "Reading a paper",
    "analyze_papers": "Analyzing papers",
    "build_graph": "Building concept graph",
    "get_citations": "Looking up citations",
    "web_search": "Searching the web",
    "extract_webpages": "Reading web pages",
    "crawl_website": "Crawling a site",
}


def _message_text(message: Any) -> str:
    return str(message.text).strip()


def run_agent_turn(req: AgentRequest, emit: Callable[[dict], None]) -> dict[str, Any]:
    """Run (or resume) one agent turn, streaming tool cards and artifacts through `emit`."""
    from langgraph.errors import GraphRecursionError
    from langgraph.types import Command

    from agent import finalize, get_agent

    agent = get_agent()
    settings = req.settings.model_dump()
    # One yes covers the rest of this turn, so a multi-step web lookup is not asked about again and again.
    if req.resume in ("allow", "always"):
        settings["allow_web"] = True
    claims: list[dict[str, str]] = []
    flags: dict[str, bool] = {}
    config = {
        "configurable": {
            "thread_id": req.thread_id,
            "emit": emit,
            "settings": settings,
            "claims": claims,
            "flags": flags,
            # Shared across the turn's tool calls (LangChain copies config per call, so create it up front).
            "web_seen": set(),
            "search_seen": {},
        },
        "recursion_limit": int(os.environ.get("AGENT_STEP_LIMIT", "24")),
    }
    if req.resume:
        payload: Any = Command(resume=req.resume)
        emit({"type": "progress", "line": "Continuing after your answer"})
    elif req.question:
        payload = {"messages": [("user", req.question)]}
        emit({"type": "progress", "line": "Thinking"})
    else:
        raise ValueError("Send a question or a resume answer.")

    final_text = ""
    approval: dict[str, Any] | None = None
    used_papers = False
    try:
        for update in agent.stream(payload, config, stream_mode="updates"):
            if "__interrupt__" in update:
                approval = dict(update["__interrupt__"][0].value)
                continue
            for node, data in update.items():
                messages = (data or {}).get("messages", [])
                if node == "model" and messages:
                    message = messages[-1]
                    if message.tool_calls:
                        for call in message.tool_calls:
                            if call["name"] not in ("web_search", "extract_webpages", "crawl_website"):
                                used_papers = True
                            emit(
                                {
                                    "type": "tool",
                                    "id": call["id"],
                                    "status": "running",
                                    "name": call["name"],
                                    "label": _TOOL_LABELS.get(call["name"], call["name"]),
                                    "detail": str(call["args"].get("query") or call["args"].get("paper_id") or ""),
                                }
                            )
                        emit({"type": "progress", "line": _TOOL_LABELS.get(message.tool_calls[0]["name"], "Working")})
                    else:
                        final_text = _message_text(message)
                elif node == "tools":
                    for message in messages:
                        emit(
                            {
                                "type": "tool",
                                "id": message.tool_call_id,
                                "status": "error" if getattr(message, "status", "") == "error" else "done",
                            }
                        )
    except GraphRecursionError:
        # Answer from what was gathered instead of throwing the whole turn away.
        emit({"type": "progress", "line": "Step limit reached, answering from what was found"})
        final_text = finalize(agent, config)

    return {
        "content": "" if approval else final_text,
        "claims": claims,
        "approval": approval,
        "is_unsourced": bool(flags.get("used_web")) and not used_papers,
        "is_fallback": False,
        "intent": "agent",
        "thread_id": req.thread_id,
    }


async def _agent_stream(req: AgentRequest) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, Any] | None] = asyncio.Queue()

    def emit(event: dict) -> None:
        kind = event.get("type", "progress")
        loop.call_soon_threadsafe(queue.put_nowait, (kind, event))

    def worker() -> None:
        try:
            result = run_agent_turn(req, emit)
            emit({"type": "result", **result})
        except Exception as exc:
            logger.exception("agent turn failed")
            emit({"type": "error", "detail": f"{exc.__class__.__name__}: {exc}"})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    loop.run_in_executor(None, worker)
    while (item := await queue.get()) is not None:
        yield _sse(*item)


@app.post("/api/agent")
async def agent_chat(req: AgentRequest) -> StreamingResponse:
    """One agent turn as Server-Sent Events: progress, tool, artifact, then result | error."""
    return StreamingResponse(
        _agent_stream(req),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/threads/{thread_id}/artifacts")
def thread_artifacts(thread_id: str) -> list[dict[str, Any]]:
    """Every paper table of a thread, in the shape the UI renders (used to restore a chat)."""
    from serialize import artifact_to_ui

    return [artifact_to_ui(a) for a in artifacts.for_thread(thread_id) if a["kind"] == "paper_table"]

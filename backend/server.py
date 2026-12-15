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

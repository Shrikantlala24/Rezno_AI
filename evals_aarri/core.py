"""Agent-side logic shared by the Harbor adapter and the local runner (no harbor imports)."""

import asyncio
import json
import os
import re
import uuid
from pathlib import Path

import httpx

REZNO_URL = os.environ.get("REZNO_URL", "http://127.0.0.1:8000")
GEMINI_MODEL = os.environ.get("BARE_MODEL", "gemini-3.1-flash-lite")
MAX_FILE_BYTES = 120_000
MAX_TOTAL_BYTES = 260_000

PROMPT = """You are completing a task that normally runs in a sandbox. You cannot run commands or save
files yourself, so the files that already exist in /app are pasted below and you must write your
output files in your reply.

=== TASK INSTRUCTION ===
{instruction}

=== FILES CURRENTLY IN /app ===
{files}

=== HOW TO ANSWER ===
Do the task. Then give the FINAL content of every file the task asks you to produce, each one
exactly like this (the marker lines are read by a program):

<<<FILE /app/some/path.ext>>>
the complete file content, in exactly the format the task requires
<<<END>>>

Write one such block per required output file. Do not wrap file content in code fences. Do not
shorten or summarise file content: the files are graded automatically against the task's required
format and fields."""

# The closing ">>>" on the FILE line is optional: a missing one is a typo, not a wrong answer.
FILE_RE = re.compile(r"<<<FILE\s+(/[^\s>]+)[ \t]*(?:>>>)?[ \t]*\n(.*?)\n?<<<END>>>", re.S)


def backend_env() -> dict[str, str]:
    """GOOGLE_API_KEY lives in backend/.env; read it without ever printing it."""
    env_path = Path(__file__).resolve().parent.parent / "backend" / ".env"
    out: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                out[key.strip()] = value.strip().strip('"').strip("'")
    return out




async def rezno_ask(question: str) -> tuple[str, dict]:
    """The full Rezno agent through its HTTP API."""
    thread = f"aarri-{uuid.uuid4().hex[:10]}"
    settings = {"per_query": 40, "top_k": 20, "response_length": "detailed", "allow_web": True,
                "sources": ["arxiv", "semantic_scholar", "openalex"]}
    tools: list[dict] = []
    payload: dict = {"thread_id": thread, "question": question, "settings": settings}
    content = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=15)) as client:
        for _ in range(4):  # an approval pause may need a resume
            result: dict | None = None
            async with client.stream("POST", f"{REZNO_URL}/api/agent", json=payload) as resp:
                resp.raise_for_status()
                event = None
                async for line in resp.aiter_lines():
                    if line.startswith("event: "):
                        event = line[7:].strip()
                    elif line.startswith("data: ") and event:
                        body = json.loads(line[6:])
                        if event == "tool" and body.get("status") != "running" and body.get("label"):
                            tools.append({k: body.get(k) for k in ("label", "detail", "status")})
                        elif event == "result":
                            result = body
                        elif event == "error":
                            raise RuntimeError(body.get("detail", "agent error"))
            if result is None:
                raise RuntimeError("Rezno closed the stream without a result")
            if result.get("approval"):
                payload = {"thread_id": thread, "resume": "always", "settings": settings}
                continue
            content = result.get("content", "")
            break
    return content, {"agent": "rezno", "thread": thread, "tools": tools, "answer_chars": len(content)}


async def bare_ask(question: str) -> tuple[str, dict]:
    """The same Gemini model with the same prompt, no tools, no Rezno system prompt."""
    key = backend_env().get("GOOGLE_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_API_KEY not found in backend/.env")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {"contents": [{"role": "user", "parts": [{"text": question}]}],
            "generationConfig": {"temperature": 0.0}}
    finish = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=15)) as client:
        for attempt in range(1, 4):  # an empty reply is retried; HTTP errors (429) bubble up to the runner
            resp = await client.post(url, json=body, headers={"x-goog-api-key": key})
            resp.raise_for_status()
            cand = (resp.json().get("candidates") or [{}])[0]
            finish = cand.get("finishReason", "")
            parts = cand.get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
            if text.strip():
                break
            await asyncio.sleep(5)
    return text, {"agent": "bare-gemini", "model": GEMINI_MODEL, "answer_chars": len(text), "finish": finish}

"""Replay one task against Rezno and print every event (what the agent actually did)."""
import asyncio, json, shutil, sys, uuid
import httpx
import run_local as r
from core import PROMPT

async def main(task: str):
    root = r.RUNS / "trace" / task
    if root.exists(): shutil.rmtree(root)
    root.mkdir(parents=True)
    r.build_sandbox(r.TASKS / task, root)
    q = PROMPT.format(instruction=(r.TASKS / task / "instruction.md").read_text(encoding="utf-8").strip(),
                      files=r.read_files(root / "app"))
    payload = {"thread_id": "trace-" + uuid.uuid4().hex[:8], "question": q,
               "settings": {"per_query": 40, "top_k": 20, "response_length": "detailed", "allow_web": True,
                            "sources": ["arxiv", "semantic_scholar", "openalex"]}}
    n = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=15)) as c:
        async with c.stream("POST", "http://127.0.0.1:8000/api/agent", json=payload) as resp:
            ev = None
            async for line in resp.aiter_lines():
                if line.startswith("event: "): ev = line[7:].strip()
                elif line.startswith("data: ") and ev:
                    b = json.loads(line[6:])
                    if ev == "tool" and b.get("status") == "running":
                        n += 1; print(f"#{n:02} TOOL {b.get('name')}  {str(b.get('detail'))[:100]}")
                    elif ev == "tool" and b.get("status") == "done" and b.get("output"):
                        print("      ->", b["output"].replace("\n", " | ")[:160])
                    elif ev == "result":
                        print("RESULT chars=", len(b.get("content", "")), "approval=", bool(b.get("approval")))
                        print(b.get("content", "")[:600])
                    elif ev == "error":
                        print("ERROR", b)
asyncio.run(main(sys.argv[1]))

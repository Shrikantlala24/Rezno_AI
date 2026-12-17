# Rezno

arXiv research agent. `backend/` is FastAPI + the research pipeline; `frontend/` is a
Vite/React/TypeScript SPA. See README.md for run instructions.

- Backend modules use flat imports (`from models import ...`); run everything from `backend/`.
- Python env: `cd backend && uv sync`. Frontend: `cd frontend && bun install`.
- Typecheck frontend: `bun run typecheck`. Build: `bun run build`.
- The UI replicates the original Reflex design exactly; styling is Tailwind classes over the
  CSS variable tokens in `frontend/src/index.css`. Keep new UI on those tokens (no hardcoded colors).
- `Version_1/` is an untracked local leftover of the old Reflex checkout; ignore it.
- UI building blocks come from [beUI](https://beui.dev) (source copied into `frontend/src/components/{agents,motion}`,
  `frontend/src/lib`). Add more with `python frontend/scripts/add-beui.py <slug>` (fetches `https://beui.dev/r/<slug>`),
  then `bun add` any deps it prints. Imports use the `@/` alias. Sounds are muted app-wide via `<SoundProvider enabled={false}>`.
- The agent is a LangGraph tool-calling loop (`backend/agent.py`, tools in `backend/tools.py`), served by
  `POST /api/agent` as SSE: `progress`, `tool` (step cards), `artifact` (a paper table), then `result` | `error`.
  Threads are saved server-side in `backend/data/rezno.db` (SQLite checkpointer); the browser only sends a `thread_id`.
  Tools return short rows to the model; full tables/graphs go to the UI as artifacts (`backend/artifacts.py`).
- Live web search pauses the graph with `interrupt()`. The result carries an `approval`; the client answers with
  `resume: "allow" | "always" | "deny"` on the same thread. `backend/server.py` still has the old fixed-pipeline
  `/api/chat` for reference; the UI no longer uses it.
- Paper sources: arXiv, Semantic Scholar, OpenAlex (`backend/sources.py`), merged and deduplicated. Set `S2_API_KEY`
  (free) in `backend/.env`, otherwise Semantic Scholar rate-limits (HTTP 429) and the UI shows a banner.

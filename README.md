# Rezno

An arXiv research agent. Ask a question; it plans search variants, retrieves and
ranks papers, synthesizes an evidence-linked answer, and maps the concepts around
the result set.

| Layer    | Stack                                                                 |
| -------- | --------------------------------------------------------------------- |
| Frontend | Vite · React 19 · TypeScript · Tailwind v4 · Zustand · react-force-graph |
| Backend  | FastAPI · LangChain (Gemini / Anthropic) · sentence-transformers · arxiv |

```
frontend/   React SPA (talks to /api, proxied to :8000 in dev)
backend/    FastAPI server + research pipeline (plan → search → rank → synthesize → graph)
docs/       design notes, plans, and archived material from the Reflex era
```

## Run it

Backend (Python ≥ 3.11, [uv](https://docs.astral.sh/uv/)):

```powershell
cd backend
copy .env.example .env      # add GOOGLE_API_KEY (or ANTHROPIC_API_KEY)
uv sync
uv run uvicorn server:app --port 8000
```

The first start takes ~30 s while the ranking model loads.

Frontend (Node ≥ 20 or Bun):

```powershell
cd frontend
bun install                 # or: npm install
bun run dev                 # or: npm run dev   → http://localhost:5173
```

## API

| Method | Path                      | Purpose                                                              |
| ------ | ------------------------- | -------------------------------------------------------------------- |
| POST   | `/api/agent`              | One agent turn as SSE: `progress`, `tool`, `artifact`, then `result` or `error` |
| GET    | `/api/threads/{id}/artifacts` | Paper tables of a saved thread                                  |
| POST   | `/api/chat`               | Old fixed pipeline (unused by the UI)                                |
| GET    | `/api/citations/{arxiv}`  | References and citing papers (Semantic Scholar)                      |
| POST   | `/api/bibtex`             | BibTeX for a list of papers                                          |
| GET    | `/api/health`             | Liveness                                                             |

The server is stateless: the browser keeps the conversation and research runs
(persisted to `localStorage`) and sends the context each turn needs.

## UI components

The frontend uses [beUI](https://beui.dev) components (message bubbles, streaming response, agent activity,
research-plan todo list, tool approval, usage meter, select, tabs, etc.), copied in as source and themed with the Rezno
tokens. Add more with `python frontend/scripts/add-beui.py <slug>`.

## Pipeline

`route` classifies each message (`new_search`, `follow_up_grounded`,
`follow_up_general`). A new search runs `plan_query → search → rank →
synthesize → graph` in a fixed order — no LLM orchestration, because there is no
decision for a model to make. Provider order: `LLM_MODEL`, then Gemini, then Anthropic.

`backend/evals/` holds the retrieval evaluation scripts.

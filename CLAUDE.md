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
- Live web search is approval-gated: `/api/chat` returns an `approval` object for general follow-ups unless the request
  sets `allow_web`; the client re-sends with `force_intent` + `allow_web` after the user approves.

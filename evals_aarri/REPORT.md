# Rezno on AARRI-Bench (literature subset): evaluation report

**Benchmark:** AARRI-Bench, "Act As a Real Research Intern" (arXiv 2606.07462), 82 containerized tasks graded by pytest.
**Subset:** 10 text-only tasks that a literature agent could attempt (no code execution needed).
**Agents:** `rezno` = the full agent (`/api/agent`, LangGraph loop, search/verify tools). `bare` = the same Gemini model
(`gemini-3.1-flash-lite`), same prompt, no tools, no Rezno system prompt. Single run per task per agent.

## Method and caveats (read before quoting numbers)
- Docker Desktop could not start on this machine (stale socket files in its runtime folder), so the official Harbor
  container run was not possible. `run_local.py` rebuilds each task's `/app` from its own Dockerfile and runs the task's
  own `tests/test_outputs.py`, remapping only `/app`, `/tests`, `/logs` into a temp folder. Results are not official.
- Agents cannot touch files, so the harness pastes every file under `/app` into the prompt and asks for each output file
  between `<<<FILE path>>>` markers. The harness adds no reasoning of its own.
- 10 of 82 tasks, one run each, a small flash-lite model: a 1-2 task gap between agents is within noise. Not comparable
  to the leaderboard (best published: 68.3%).
- A first run was discarded: my sandbox builder used the WSL `bash`, so tasks whose files are created by `RUN printf`
  had empty folders, and Gemini's free tier returned 429s. Both were fixed (Git Bash, retries) and everything was rerun.
- Semantic Scholar was rate-limited throughout (no `S2_API_KEY`); Rezno searched with arXiv + OpenAlex only.

## Results
| Task | bare | rezno | note |
| --- | --- | --- | --- |
| citation-integrity | PASS 6/6 | PASS 6/6 | |
| citation-cascade-trace | PASS 9/9 | PASS 9/9 | |
| scoop-collision | PASS 6/6 | PASS 6/6 | |
| reviewer-response | PASS 5/5 | **ERROR (step limit)** | Rezno looped on web_search |
| paper-review | PASS 1/1 | fail 0/1 | planted-error detection; within noise |
| cite-misuse | fail 5/9 | fail 7/9 | Rezno better, still misses yang_2022 / zhang_2024 |
| camera-ready-revision | fail 8/11 | fail 9/11 | both keep a bad baseline / drop alpha_t |
| contribution-triviality | fail 3/5 | fail 3/5 | both ignore "exactly 2 lines" format |
| hallucination-trap | fail 0/5 | fail 0/5 | both correctly refused, but wrote no file (format) |
| paper-search | fail 0/11 | **ERROR (step limit)** | the task Rezno is built for |

**Task pass: bare 5/10, rezno 3/10. Tests passed: bare 43/68, rezno 40/68.**

## What the evidence says
1. **Rezno's retrieval is good; its control flow loses the task.** On `paper-search`, the right paper is in the top-20
   table for 5/5 targets with at least one plain keyword phrasing (ranks: ProxyCLIP 8, Open3DIS 1, UniGeoSeg 18,
   Object-VOS 2, EOV-Seg 3). But the agent never reached an answer: it ran 24 tool calls and hit the step limit.
2. **Quoted-phrase queries hurt retrieval.** When Rezno rewrote queries as AND-ed quoted phrases, Open3DIS and UniGeoSeg
   dropped out of the top 20 entirely (rank 1 -> none, 18 -> none).
3. **web_search returns nothing without a Tavily key and the agent does not notice.** The tool output was empty
   (`No web results`), yet the agent repeated near-identical web searches (same query up to 4 times).
4. **The system prompt makes it tool-happy on non-research tasks.** `reviewer-response` is "write a rebuttal from two
   documents"; Rezno web-searched `curl -I https://httpbin.org/status/404` repeatedly until the step limit. The baseline
   answered in 11 s.
5. **A step limit throws the whole answer away.** The user gets an error even when the agent has gathered plenty.
6. **Format instructions lose to Rezno's style rules** (and to the model in general): `contribution-triviality` wants
   exactly 2 lines; both agents wrote a long review.

## Recommended fixes, in priority order
1. On step limit (or after N repeated/empty tool calls), force a final answer from what was gathered instead of erroring.
2. Deduplicate identical tool calls (return "already searched, no new results") and cap web_search at ~2 per turn.
3. Make an empty tool result explicit ("0 results; do not repeat") and, in `web_search`, say when no search key is set.
4. Prompt: if the user supplied the documents to work from, answer from them; use tools only for missing facts.
   Tell the model to write plain keyword queries, not quoted phrases.
5. Add the free Semantic Scholar key (the third source was dead for the whole run).
6. When a task fixes an output format, obey it over the default answer style.
7. Re-run this subset after fixes (`python run_local.py --tasks ...`; `trace_rezno.py <task>` replays one task with every tool call).

## Files
`runs/full2/` results per agent/task (`answer.txt`, `result.json`, `sandbox/`), `runs/full2/summary.json`,
`run_local.py`, `core.py`, `rezno_agents.py` (Harbor adapter for when Docker works), `trace_rezno.py`.

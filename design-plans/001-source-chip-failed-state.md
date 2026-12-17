# 001 — Label a failed source as "failed", not "no results"

- **Status:** Proposed (not started)
- **Surface:** Rezno frontend, research workspace, run strip (`frontend/src/components/WorkspaceRail.tsx`)
- **Plan written against:** commit `68d245a` on branch `restore/09e0d0c`. The working tree had uncommitted
  changes to `WorkspaceRail.tsx` (the per-source chips are not committed yet), so re-open the file and
  confirm the line numbers below before editing.
- **Template note:** the `improve-ui` skill's `references/plan-template.md` was not available, so this plan
  uses its own structure. It is written to be read with no other context.

## Problem

Above the paper table, the workspace shows one chip per source with how many results it returned
(for example `arXiv 40`, `OpenAlex 40`). A source that returned zero results shows the chip text
**"no results"**.

When a source *errors* (for example Semantic Scholar answering HTTP 429), its count is also zero, so its
chip also says "no results". The banner directly above the chips says that same source failed
(`Semantic Scholar: rate limited ...`). The two statements about one source contradict each other:
"failed" versus "searched and found nothing". A researcher reading it will conclude Semantic Scholar has
nothing on the topic, when it was never searched.

## Evidence

**Contract (same-task contradiction in user-facing content).** In one view, the banner reports a source
failure and the chip for the same source reports an empty result.

**Runtime path (proved in source):**

1. `backend/sources.py:53` returns `[], f"Semantic Scholar: {last_error}"` on failure, and
   `backend/sources.py:101` returns `[], f"OpenAlex: {exc}"`.
2. `backend/tools.py:90` returns `f"arXiv: {res.errors[0]}"` for arXiv failures.
3. `backend/tools.py:122-124` stores `"source_counts": counts` and `"search_error": "; ".join(errors)` on the
   paper-table artifact. Counts are keyed by exactly `"arXiv"`, `"Semantic Scholar"`, `"OpenAlex"`
   (the `names` map in `search_papers`), which are the same names that prefix each error string.
4. `frontend/src/types.ts:105,112` types them as `Run.search_error: string` and
   `Run.source_counts?: Record<string, number>`.
5. `frontend/src/components/WorkspaceRail.tsx:99` passes `run.search_error` to `StatusBanner` (printed at `:52`
   for `partial_results`). The chips at `:101-117` print `n === 0 ? "no results" : n` and never look at
   `run.search_error`.

**Correction is determined.** Every error string begins with `"<source name>:"`, and the count keys are the
same names, so "this source failed" is derivable from data the component already receives. No new data,
token or copy source is needed beyond the one word "failed".

## Change (one change)

In `frontend/src/components/WorkspaceRail.tsx`, inside the `source_counts` chips (`:101-117`), show
**"failed"** instead of **"no results"** when the count is 0 *and* the run's `search_error` has a segment
beginning with that source's name followed by a colon. Keep "no results" for a zero count with no error.

Reference implementation (adapt to the surrounding code; keep existing classes):

```tsx
// Segments are joined with "; " and each begins with "<Source name>:" (see backend/tools.py:124).
const failedSources = new Set(
  (run?.search_error ?? "")
    .split("; ")
    .map((part) => /^(arXiv|Semantic Scholar|OpenAlex):/.exec(part)?.[1])
    .filter((name): name is string => Boolean(name)),
);
```

and in the chip:

```tsx
{name}{" "}
<span className="text-[var(--muted-foreground)]">
  {n > 0 ? n : failedSources.has(name) ? "failed" : "no results"}
</span>
```

Notes for the executor:

- Compute `failedSources` once per render of the run strip (it belongs next to the `run` selector in the
  component that renders the chips), not per chip.
- Do **not** change colors, spacing, the dashed border, or the banner. A zero-count chip keeps the existing
  dashed, muted style whether it says "failed" or "no results".
- Do **not** change any backend file. The error strings already carry the source name.
- If a new source is added later, add its name to the regular expression (or build the expression from
  `Object.keys(run.source_counts)`, which is preferable: it avoids a second list of source names).

## Reuse

No new primitive, token or component. Reuse the existing chip markup, `cn` from `../lib/ui`, and the
existing `run.search_error` / `run.source_counts` fields.

## Out of scope

- Rewording the banner (`StatusBanner`, `WorkspaceRail.tsx:38-60`).
- The header subtitle "arXiv retrieval ...", the "Papers kept per search" setting label, and the
  graph/avatar hardcoded colors. These were audited and rejected as findings (see the audit report).
- Retrying a failed source, or any change to search behavior.

## Acceptance criteria

1. With Semantic Scholar failing (HTTP 429 or any error), its chip reads `Semantic Scholar failed`, and the
   banner still names the same failure.
2. A source that returns zero results **without** an error still reads `no results`.
3. A source with results still shows its count.
4. No other text, color or spacing in the run strip changes.
5. `cd frontend && bun run typecheck` and `bun run build` pass.

## Verification

1. Failure case: run the backend without `S2_API_KEY` (Semantic Scholar then returns HTTP 429, which is the
   normal unauthenticated behavior) and search any topic, for example "efficient LLM tool calling".
   Expected: `arXiv 40`, `Semantic Scholar failed`, `OpenAlex 40`, and the banner naming Semantic Scholar.
2. Genuine-empty case: search a nonsense string such as "zzqxv qwplm krtt". Expected: sources that returned
   nothing without erroring show `no results`, and no failure banner appears for them.
3. Typecheck and build as above.

## Rollback

Revert the single edit in `WorkspaceRail.tsx`. Nothing else depends on it.

## Documentation changes

None accepted. `CLAUDE.md` needs no update.

import { ChevronDown, Download, FileText, Link as LinkIcon, Search } from "lucide-react";
import { useState } from "react";
import { AnimatedBadge } from "@/components/motion/animated-badge";
import { Collapsible, CollapsibleContent, CollapsibleIndicator, CollapsibleTrigger } from "@/components/motion/collapsible";
import { selectCurrentRun, useApp } from "../store";
import { cn, disclosureBtn, emptyIcon, eyebrow, focusRing, insetPanel, spinner, textBtn } from "../lib/ui";
import type { CitationEntry, Paper, ScreenStatus } from "../types";

const pillBase = `h-8 rounded-full border px-4 text-xs uppercase tracking-[0.08em] transition-colors duration-150 ${focusRing}`;

const badgeStatus = {
  keep: "success",
  maybe: "warning",
  skip: "neutral",
  unreviewed: "neutral",
} as const;

function ScreeningControls({ paper }: { paper: Paper }) {
  const setStatus = useApp((s) => s.setStatus);
  const options: [ScreenStatus, string][] = [["keep", "Keep"], ["maybe", "Maybe"], ["skip", "Skip"]];
  return (
    <div className="mt-[12px] flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-center gap-2">
        {options.map(([value, label]) => (
          <button
            key={value}
            onClick={() => setStatus(paper.arxiv_id, value)}
            className={cn(
              pillBase,
              paper.status === value
                ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                : "border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)]",
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <AnimatedBadge status={badgeStatus[paper.status]} size="sm" showIcon={paper.status !== "unreviewed"}>
        screening · {paper.status}
      </AnimatedBadge>
    </div>
  );
}

function CitationRow({ paper, entry, index }: { paper: Paper; entry: CitationEntry; index: number }) {
  const add = useApp((s) => s.addCitationPaper);
  return (
    <div className="flex items-start gap-3 border-t border-[var(--border)] px-3 py-[10px] first:border-t-0">
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-snug text-[var(--foreground)]">{entry.title}</p>
        <p className="mt-1 text-xs text-[var(--muted-foreground)]">
          <span>{entry.year}</span>
          {entry.authors && <span> · {entry.authors}</span>}
        </p>
      </div>
      {entry.arxiv_id ? (
        <button
          onClick={() => add(paper.arxiv_id, index)}
          className={`h-8 shrink-0 rounded-full border border-[var(--border)] bg-[var(--card)] px-3 text-xs uppercase tracking-[0.08em] text-[var(--foreground)] transition-colors duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`}
        >
          Add
        </button>
      ) : (
        <span className="shrink-0 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
          no arxiv id
        </span>
      )}
    </div>
  );
}

function CitationGroup({
  paper, kind, label, entries,
}: { paper: Paper; kind: CitationEntry["kind"]; label: string; entries: CitationEntry[] }) {
  return (
    <div className="border-t border-[var(--border)] first:border-t-0">
      <p className="px-3 py-2 text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
        {label}
      </p>
      <div className="border-t border-[var(--border)]">
        {entries.map((entry, index) =>
          entry.kind === kind ? (
            <CitationRow key={index} paper={paper} entry={entry} index={index} />
          ) : null,
        )}
      </div>
    </div>
  );
}

function CitationPanel({ paper }: { paper: Paper }) {
  const id = paper.arxiv_id;
  const open = useApp((s) => s.expandedCitations.includes(id));
  const fetching = useApp((s) => s.fetchingCitations.includes(id));
  const fetched = useApp((s) => s.fetchedCitations.includes(id));
  const entries = useApp((s) => s.citationsByPaper[id]) ?? [];
  const toggle = useApp((s) => s.toggleCitations);
  const fetchFor = useApp((s) => s.fetchCitationsFor);

  return (
    <Collapsible open={open} onOpenChange={() => toggle(id)} className={`mt-3 ${insetPanel}`}>
      <CollapsibleTrigger className={disclosureBtn}>
        <CollapsibleIndicator className="grid size-3 place-items-center" />
        <span>Citation chaining</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="border-t border-[var(--border)]">
          <div className="px-3 py-3">
            <button onClick={() => fetchFor(id)} disabled={fetching} className={textBtn}>
              {fetching ? (
                <div className={`h-[13px] w-[13px] ${spinner}`} />
              ) : (
                <LinkIcon className="h-[14px] w-[14px]" />
              )}
              <span>{fetching ? "Fetching citation data…" : "Fetch references and citing papers"}</span>
            </button>
            {!fetched && (
              <p className="mt-2 text-xs leading-relaxed text-[var(--muted-foreground)]">
                Pull references and forward citations from Semantic Scholar.
              </p>
            )}
          </div>
          {fetched &&
            (entries.length > 0 ? (
              <div>
                <CitationGroup paper={paper} kind="reference" label="References" entries={entries} />
                <CitationGroup paper={paper} kind="citing" label="Citing papers" entries={entries} />
              </div>
            ) : (
              <p className="border-t border-[var(--border)] px-3 py-3 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
                No citation data available.
              </p>
            ))}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

const isArxivId = (id: string) => /^(\d{4}\.\d{4,5}|[a-z-]+(\.[A-Z]{2})?\/\d{7})/.test(id);

/** Screening, notes and citation chaining for one paper (shown when its row is opened). */
function PaperDetails({ paper }: { paper: Paper }) {
  const setNote = useApp((s) => s.setNote);
  return (
    <div className="border-t border-[var(--border)] bg-[var(--secondary)] px-3 pb-4 pt-1">
      <ScreeningControls paper={paper} />
      <input
        name="screening-note"
        aria-label={`Screening note for ${paper.title}`}
        autoComplete="off"
        placeholder="Add a short screening note…"
        value={paper.note}
        onChange={(e) => setNote(paper.arxiv_id, e.target.value)}
        className={`mt-[10px] h-9 w-full rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] px-3 text-sm text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] focus:outline-hidden ${focusRing}`}
      />
      {isArxivId(paper.arxiv_id) ? (
        <CitationPanel paper={paper} />
      ) : (
        <p className="mt-3 text-xs text-[var(--muted-foreground)]">
          Citation chaining needs an arXiv id, and this paper has none.
        </p>
      )}
    </div>
  );
}

/** Match score as a ruler: 20 ticks, a taller mark every fifth, filled up to the score. */
function Ruler({ value }: { value: number }) {
  const ticks = 20;
  const filled = Math.round((Math.min(100, Math.max(0, value)) / 100) * ticks);
  return (
    <span aria-hidden className="flex h-3 flex-1 items-end gap-[2px]">
      {Array.from({ length: ticks }, (_, i) => (
        <span
          key={i}
          className={cn(
            "w-[3px] rounded-[1px]",
            i % 5 === 4 ? "h-3" : "h-2",
            i < filled ? "bg-[var(--foreground)]" : "bg-[var(--border)]",
          )}
        />
      ))}
    </span>
  );
}

const GRID =
  "grid grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)_minmax(0,1.5fr)] gap-x-4 gap-y-3 max-[899px]:grid-cols-1";

const linkCls =
  "-my-2 rounded-sm px-1 py-2 text-xs text-[var(--link)] hover:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-[var(--ring)]";

/** Shorten at a word boundary and end with an ellipsis. */
const clip = (text: string, max: number) => {
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), max * 0.6)).trimEnd()}…`;
};

/** The source's own TL;DR when it has one; otherwise the abstract's opening line, labelled as such. */
const gistOf = (p: Paper): { label: string; text: string } =>
  p.tldr
    ? { label: "TL;DR", text: p.tldr }
    : { label: "Opens with", text: clip(p.summary.split(/(?<=[.!?])\s/)[0] ?? p.summary, 150) };

function PaperTableRow({ paper, index }: { paper: Paper; index: number }) {
  const open = useApp((s) => s.expandedPapers.includes(paper.arxiv_id));
  const toggle = useApp((s) => s.togglePaper);
  const meta = [paper.year ?? paper.published.slice(0, 4), paper.sources?.join(" · "), paper.citation_count != null ? `${paper.citation_count.toLocaleString()} citations` : ""]
    .filter(Boolean)
    .join("  ·  ");
  const match = Math.round(paper.relevance_score * 100);
  const gist = gistOf(paper);
  return (
    <div role="row" className="border-t border-[var(--border)] first:border-t-0">
      <div className={cn(GRID, "px-3 py-3")}>
        <div role="cell" className="min-w-0">
          <p className="text-sm font-medium leading-snug text-[var(--foreground)]">
            <span className="mr-1 tabular-nums text-[var(--muted-foreground)]">{index + 1}.</span>
            <a href={paper.abs_url || undefined} target="_blank" rel="noreferrer" className="break-words hover:underline">
              {paper.title}
            </a>
          </p>
          <p className="mt-1 text-xs text-[var(--muted-foreground)]">{meta}</p>
          <p className="mt-1 text-xs leading-relaxed text-[var(--muted-foreground)]">{paper.author_line}</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1">
            {paper.abs_url && (
              <a href={paper.abs_url} target="_blank" rel="noreferrer" aria-label={`Abstract page for ${paper.title} (opens in a new tab)`} className={linkCls}>
                Abstract
              </a>
            )}
            {paper.pdf_url && (
              <a href={paper.pdf_url} target="_blank" rel="noreferrer" aria-label={`PDF for ${paper.title} (opens in a new tab)`} className={linkCls}>
                PDF
              </a>
            )}
            {paper.doi && (
              <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noreferrer" aria-label={`DOI for ${paper.title} (opens in a new tab)`} className={linkCls}>
                DOI
              </a>
            )}
            <button
              type="button"
              onClick={() => toggle(paper.arxiv_id)}
              aria-expanded={open}
              className={cn("ml-auto flex items-center gap-1 rounded-sm px-1 py-1 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]", focusRing)}
            >
              Screen and cite
              <ChevronDown aria-hidden className={cn("size-3 transition-transform", open && "rotate-180")} />
            </button>
          </div>
        </div>
        <div role="cell" className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-sm tabular-nums text-[var(--foreground)]">{match}%</span>
            <span className="text-xs text-[var(--muted-foreground)]">match</span>
            <Ruler value={match} />
            {paper.status !== "unreviewed" && (
              <AnimatedBadge status={badgeStatus[paper.status]} size="sm" showIcon>
                {paper.status}
              </AnimatedBadge>
            )}
          </div>
          <p className="mt-2 text-[13px] leading-relaxed text-[var(--foreground)]">
            <span className="mr-1 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">{gist.label}</span>
            {gist.text}
          </p>
        </div>
        <div role="cell" className="min-w-0">
          <span className="mb-1 hidden text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)] max-[899px]:block">Abstract</span>
          <p className={cn("text-xs leading-relaxed text-[var(--muted-foreground)]", open ? "" : "line-clamp-6")}>{paper.summary}</p>
        </div>
      </div>
      {open && <PaperDetails paper={paper} />}
    </div>
  );
}

type SortKey = "relevance" | "year" | "citations";
const SORTS: [SortKey, string][] = [["relevance", "Relevance"], ["year", "Newest"], ["citations", "Citations"]];

function SearchingSkeleton() {
  return (
    <div role="status" aria-busy="true" aria-label="Searching for papers" className="grid gap-2">
      <p className="mb-2 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
        Searching arXiv, Semantic Scholar and OpenAlex…
      </p>
      {[0, 1, 2, 3, 4].map((i) => (
        <div
          key={i}
          className="h-[88px] animate-pulse rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)]"
          style={{ animationDelay: `${i * 120}ms`, opacity: 1 - i * 0.14 }}
        />
      ))}
    </div>
  );
}

export function PapersTab() {
  const run = useApp(selectCurrentRun);
  const download = useApp((s) => s.downloadBibtex);
  const searching = useApp((s) => s.isThinking && s.liveTools.some((t) => t.name === "search_papers" && t.status === "running"));
  const [sort, setSort] = useState<SortKey>("relevance");
  const [filter, setFilter] = useState("");

  if (searching && (!run || run.papers.length === 0)) return <SearchingSkeleton />;

  if (!run || run.papers.length === 0) {
    return (
      <div className="flex min-h-[260px] flex-col items-center justify-center rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)] p-8 text-center">
        <div className={emptyIcon}>
          <FileText className="h-[18px] w-[18px] text-[var(--muted-foreground)]" />
        </div>
        <p className="mb-2 text-lg tracking-[-0.02em] text-[var(--foreground)]">
          No papers in this workspace yet.
        </p>
        <p className="mx-auto max-w-[380px] text-sm leading-relaxed text-[var(--muted-foreground)]">
          Ask a research question. Each search the agent runs appears here as a paper table.
        </p>
      </div>
    );
  }

  const needle = filter.trim().toLowerCase();
  const rows = run.papers
    .filter((p) => !needle || `${p.title} ${p.author_line} ${p.tldr ?? ""}`.toLowerCase().includes(needle))
    .sort((a, b) =>
      sort === "year"
        ? (b.year ?? 0) - (a.year ?? 0)
        : sort === "citations"
          ? (b.citation_count ?? -1) - (a.citation_count ?? -1)
          : b.relevance_score - a.relevance_score,
    );
  const kept = run.papers.filter((p) => p.status === "keep").length;

  return (
    <div className="flex w-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
        <p className="text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
          {rows.length === run.papers.length ? `${run.papers.length} papers` : `${rows.length} of ${run.papers.length} papers`} · {kept} kept
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative">
            <span className="sr-only">Filter papers</span>
            <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 size-[14px] -translate-y-1/2 text-[var(--muted-foreground)]" />
            <input
              type="search"
              name="paper-filter"
              autoComplete="off"
              placeholder="Filter papers…"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className={`h-9 w-[180px] rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] pl-8 pr-3 text-sm text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] ${focusRing}`}
            />
          </label>
          <div role="group" aria-label="Sort papers" className="flex h-9 items-center rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] p-0.5">
            {SORTS.map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={sort === key}
                onClick={() => setSort(key)}
                className={cn(
                  "h-full rounded-[calc(var(--radius-md)-2px)] px-2.5 text-xs transition-colors",
                  sort === key ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]",
                  focusRing,
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <button onClick={download} className={textBtn}>
            <Download className="h-[14px] w-[14px]" />
            <span>BibTeX</span>
          </button>
        </div>
      </div>
      <div role="table" aria-label="Papers" className="overflow-clip rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)]">
        <div role="row" className={cn(GRID, "sticky -top-4 z-10 border-b border-[var(--border)] bg-[var(--secondary)] px-3 py-2 max-[899px]:hidden")}>
          {["Paper", "Relevance and TL;DR", "Abstract"].map((h) => (
            <span key={h} role="columnheader" className={eyebrow}>
              {h}
            </span>
          ))}
        </div>
        {rows.length ? (
          rows.map((paper, i) => <PaperTableRow key={paper.arxiv_id} paper={paper} index={i} />)
        ) : (
          <p className="px-3 py-6 text-center text-sm text-[var(--muted-foreground)]">No paper matches “{filter}”.</p>
        )}
      </div>
    </div>
  );
}

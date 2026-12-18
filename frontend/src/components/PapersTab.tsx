import { FileText, Link as LinkIcon, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Sparkline } from "@/components/charts/sparkline";
import { DownloadButton } from "@/components/motion/download-button";
import { Drawer } from "@/components/motion/drawer";
import { Table, type TableColumn } from "@/components/motion/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/motion/tabs";
import { AnimatedBadge } from "@/components/motion/animated-badge";
import { Collapsible, CollapsibleContent, CollapsibleIndicator, CollapsibleTrigger } from "@/components/motion/collapsible";
import { useMedia } from "../lib/use-media";
import { selectCurrentRun, useApp } from "../store";
import { cn, disclosureBtn, emptyIcon, focusRing, insetPanel, spinner, textBtn } from "../lib/ui";
import type { CitationEntry, Paper, ScreenStatus } from "../types";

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
    <div className="flex flex-wrap items-center justify-between gap-3">
      <Tabs<ScreenStatus> value={paper.status} onValueChange={(v) => setStatus(paper.arxiv_id, v)} variant="segment">
        <TabsList aria-label={`Screening for ${paper.title}`}>
          {options.map(([value, label]) => (
            <TabsTrigger key={value} value={value}>
              {label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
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

const linkCls =
  "rounded-sm px-1 py-1 text-xs text-[var(--link)] hover:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-[var(--ring)]";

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

/** Match score as a ruler: 20 ticks, a taller mark every fifth, filled up to the score. */
function Ruler({ value }: { value: number }) {
  const ticks = 20;
  const filled = Math.round((Math.min(100, Math.max(0, value)) / 100) * ticks);
  return (
    <span aria-hidden className="flex h-3 w-full items-end gap-[2px]">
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

/** Everything about one paper, in a side drawer: full abstract, screening, notes and citation chaining. */
function PaperDetail({ paper }: { paper: Paper }) {
  const setNote = useApp((s) => s.setNote);
  const meta = [paper.year ?? paper.published.slice(0, 4), paper.venue, paper.sources?.join(" · "), paper.citation_count != null ? `${paper.citation_count.toLocaleString()} citations` : ""]
    .filter(Boolean)
    .join("  ·  ");
  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-5">
      <div>
        <h3 className="break-words text-base font-semibold leading-snug tracking-[-0.02em] text-[var(--foreground)]">{paper.title}</h3>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">{meta}</p>
        <p className="mt-1 text-xs leading-relaxed text-[var(--muted-foreground)]">{paper.authors.join(", ")}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {paper.abs_url && <a href={paper.abs_url} target="_blank" rel="noreferrer" aria-label={`Abstract page for ${paper.title} (opens in a new tab)`} className={linkCls}>Abstract</a>}
          {paper.pdf_url && <a href={paper.pdf_url} target="_blank" rel="noreferrer" aria-label={`PDF for ${paper.title} (opens in a new tab)`} className={linkCls}>PDF</a>}
          {paper.doi && <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noreferrer" aria-label={`DOI for ${paper.title} (opens in a new tab)`} className={linkCls}>DOI</a>}
        </div>
      </div>
      {paper.tldr && (
        <p className="text-sm leading-relaxed text-[var(--foreground)]">
          <span className="mr-1 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">TL;DR</span>
          {paper.tldr}
        </p>
      )}
      <p className="text-sm leading-relaxed text-[var(--foreground)]">{paper.summary}</p>
      <ScreeningControls paper={paper} />
      <input
        name="screening-note"
        aria-label={`Screening note for ${paper.title}`}
        autoComplete="off"
        placeholder="Add a short screening note…"
        value={paper.note}
        onChange={(e) => setNote(paper.arxiv_id, e.target.value)}
        className={`h-9 w-full rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] px-3 text-sm text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] focus:outline-hidden ${focusRing}`}
      />
      {isArxivId(paper.arxiv_id) ? (
        <CitationPanel paper={paper} />
      ) : (
        <p className="text-xs text-[var(--muted-foreground)]">Citation chaining needs an arXiv id, and this paper has none.</p>
      )}
    </div>
  );
}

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

const ROW_HEIGHT = 124;

function useTableHeight(rows: number): number {
  const [vh, setVh] = useState(() => window.innerHeight);
  useEffect(() => {
    const on = () => setVh(window.innerHeight);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  // Header (44) plus rows, but never taller than the space left under the toolbar.
  return Math.max(260, Math.min(rows * ROW_HEIGHT + 44, vh - 360));
}

/** Papers per year, oldest to newest, for the sparkline above the table. */
function yearSeries(papers: Paper[]): { data: number[]; labels: string[] } {
  const years = papers.map((p) => p.year).filter((y): y is number => typeof y === "number");
  if (years.length < 2) return { data: [], labels: [] };
  const max = Math.max(...years);
  const min = Math.max(Math.min(...years), max - 11);
  const span = Array.from({ length: max - min + 1 }, (_, i) => min + i);
  return {
    data: span.map((y) => years.filter((v) => v === y).length),
    labels: span.map(String),
  };
}

export function PapersTab() {
  const run = useApp(selectCurrentRun);
  const download = useApp((s) => s.downloadBibtex);
  const searching = useApp((s) => s.isThinking && s.liveTools.some((t) => t.name === "search_papers" && t.status === "running"));
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [detailId, setDetailId] = useState<string | null>(null);
  // On a phone the two text columns get fixed pixel widths, so the table scrolls sideways instead of squeezing.
  const narrow = useMedia("(max-width: 899px)");

  const needle = filter.trim().toLowerCase();
  const rows = useMemo(
    () =>
      (run?.papers ?? []).filter(
        (p) => !needle || `${p.title} ${p.author_line} ${p.tldr ?? ""}`.toLowerCase().includes(needle),
      ),
    [run?.papers, needle],
  );
  const years = useMemo(() => yearSeries(run?.papers ?? []), [run?.papers]);
  const dataFrom = useMemo(() => [...new Set((run?.papers ?? []).flatMap((p) => p.sources ?? []))], [run?.papers]);
  const height = useTableHeight(rows.length);

  const columns = useMemo<TableColumn<Paper>[]>(
    () => [
      {
        key: "title",
        header: "Paper",
        width: narrow ? "250px" : "40%",
        sortable: true,
        sortValue: (p) => p.title.toLowerCase(),
        cell: (p) => (
          <div className="min-w-0 whitespace-normal py-1 pr-2">
            <p className="line-clamp-2 text-sm font-medium leading-snug text-[var(--foreground)]">
              <a href={p.abs_url || undefined} target="_blank" rel="noreferrer" className="break-words hover:underline">
                {p.title}
              </a>
            </p>
            <p className="mt-1 truncate text-xs text-[var(--muted-foreground)]">
              {[p.author_line, p.citation_count != null ? `${p.citation_count.toLocaleString()} cited` : "", p.sources?.join(" · ")].filter(Boolean).join("  ·  ")}
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-x-2">
              {p.abs_url && <a href={p.abs_url} target="_blank" rel="noreferrer" aria-label={`Abstract page for ${p.title} (opens in a new tab)`} className={linkCls}>Abstract</a>}
              {p.pdf_url && <a href={p.pdf_url} target="_blank" rel="noreferrer" aria-label={`PDF for ${p.title} (opens in a new tab)`} className={linkCls}>PDF</a>}
              {p.doi && <a href={`https://doi.org/${p.doi}`} target="_blank" rel="noreferrer" aria-label={`DOI for ${p.title} (opens in a new tab)`} className={linkCls}>DOI</a>}
              <button
                type="button"
                onClick={() => setDetailId(p.arxiv_id)}
                aria-label={`Open details for ${p.title}`}
                className={cn("rounded-sm px-1 py-1 text-xs text-[var(--foreground)] underline-offset-2 hover:underline", focusRing)}
              >
                Details
              </button>
            </div>
          </div>
        ),
      },
      {
        key: "year",
        header: "Year",
        width: "76px",
        align: "right",
        sortable: true,
        sortValue: (p) => p.year ?? 0,
        cell: (p) => <span className="tabular-nums">{p.year ?? "—"}</span>,
      },
      {
        key: "match",
        header: "Relevance",
        width: "124px",
        sortable: true,
        sortValue: (p) => p.relevance_score,
        cell: (p) => {
          const match = Math.round(p.relevance_score * 100);
          return (
            <div className="grid gap-1.5 whitespace-normal py-1">
              <span className="flex items-baseline gap-1.5">
                <span className="text-sm tabular-nums text-[var(--foreground)]">{match}%</span>
                <span className="text-xs text-[var(--muted-foreground)]">relevance</span>
              </span>
              <Ruler value={match} />
              {p.status !== "unreviewed" && (
                <AnimatedBadge status={badgeStatus[p.status]} size="sm" showIcon>
                  {p.status}
                </AnimatedBadge>
              )}
            </div>
          );
        },
      },
      {
        key: "summary",
        header: "Summary",
        width: narrow ? "280px" : "34%",
        cell: (p) => {
          const gist = gistOf(p);
          return (
            <div className="min-w-0 whitespace-normal py-1">
              <p className="line-clamp-2 text-[13px] leading-relaxed text-[var(--foreground)]">
                <span className="mr-1 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">{gist.label}</span>
                {gist.text}
              </p>
              <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-[var(--muted-foreground)]">{p.summary}</p>
            </div>
          );
        },
      },
    ],
    [narrow],
  );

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

  const kept = run.papers.filter((p) => p.status === "keep").length;
  const detail = run.papers.find((p) => p.arxiv_id === detailId);
  const exportLabel = selected.length ? `Export ${selected.length} selected` : "Export BibTeX";

  return (
    <div className="flex w-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
        <div className="flex items-center gap-3">
          <p className="text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
            {rows.length === run.papers.length ? `${run.papers.length} papers` : `${rows.length} of ${run.papers.length} papers`} · {kept} marked keep
          </p>
          {years.data.length > 1 && (
            <div className="w-[120px]" title="Papers per year">
              <Sparkline data={years.data} labels={years.labels} label="Papers per year" height={24} variant="area" />
            </div>
          )}
        </div>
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
          <DownloadButton
            aria-label={exportLabel}
            labels={{ download: exportLabel, downloading: "Preparing", downloaded: "Saved" }}
            onDownload={async (report) => {
              report(0.4);
              await download(selected);
              report(1);
            }}
          />
        </div>
      </div>
      <Table<Paper>
        data={rows}
        columns={columns}
        getRowId={(p) => p.arxiv_id}
        selectable
        selectedRowIds={selected}
        onSelectionChange={setSelected}
        defaultSort={{ key: "match", direction: "desc" }}
        rowHeight={ROW_HEIGHT}
        height={height}
        className="rounded-[var(--radius-xl)]"
        emptyState={`No paper matches “${filter}”.`}
      />
      {dataFrom.length > 0 && (
        <p className="mt-3 text-xs text-[var(--muted-foreground)]">
          Paper data from{" "}
          {dataFrom.map((name, i) => (
            <span key={name}>
              {i > 0 && (i === dataFrom.length - 1 ? " and " : ", ")}
              {name === "Semantic Scholar" ? (
                <a href="https://www.semanticscholar.org" target="_blank" rel="noreferrer" className="text-[var(--link)] hover:underline">
                  Semantic Scholar
                </a>
              ) : (
                name
              )}
            </span>
          ))}
          .
        </p>
      )}
      <Drawer
        open={Boolean(detail)}
        onOpenChange={(open) => !open && setDetailId(null)}
        side="right"
        ariaLabel={detail ? `Details for ${detail.title}` : "Paper details"}
        className="w-[min(520px,100vw)]"
      >
        {detail && <PaperDetail paper={detail} />}
      </Drawer>
    </div>
  );
}

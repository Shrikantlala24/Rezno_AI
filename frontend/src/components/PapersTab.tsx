import { Download, FileText, Link as LinkIcon } from "lucide-react";
import { AnimatedBadge } from "@/components/motion/animated-badge";
import { Collapsible, CollapsibleContent, CollapsibleIndicator, CollapsibleTrigger } from "@/components/motion/collapsible";
import { CopyButton } from "@/components/motion/copy-button";
import { selectCurrentRun, useApp } from "../store";
import {
  cn, disclosureBtn, emptyIcon, eyebrow, focusRing, insetPanel, spinner, textBtn,
} from "../lib/ui";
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

function PaperBody({ paper, index }: { paper: Paper; index: number }) {
  const setNote = useApp((s) => s.setNote);
  return (
    <div className="border-t border-[var(--border)] p-[14px]">
      <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] p-[14px]">
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 flex-1 gap-[10px]">
            <div className="grid h-7 w-7 shrink-0 place-items-center rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)]">
              <FileText className="h-[15px] w-[15px] text-[var(--muted-foreground)]" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="mb-1 text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
                {index + 1} · {paper.primary_category} · {paper.published}
              </p>
              <p className="mb-[6px] break-words text-lg font-semibold leading-snug tracking-[-0.03em] text-[var(--foreground)]">
                {paper.title}
              </p>
              <p className="flex items-center gap-1 text-xs text-[var(--muted-foreground)]">
                <span>{paper.arxiv_id}</span>
                <CopyButton value={paper.arxiv_id} aria-label={`Copy ${paper.arxiv_id}`} />
              </p>
              <p className="text-xs leading-relaxed text-[var(--muted-foreground)]">{paper.author_line}</p>
            </div>
          </div>
          <span className="shrink-0 pt-[2px] text-sm uppercase tracking-[0.04em] text-[var(--foreground)]">
            {paper.relevance_score.toFixed(3)}
          </span>
        </div>
        <div className="mt-[10px] flex items-center gap-[10px] border-t border-[var(--border)] pt-[10px]">
          <a href={paper.abs_url} target="_blank" rel="noreferrer" aria-label={`Abstract for ${paper.title} (opens in a new tab)`} className="-my-2 rounded-sm px-1 py-2 text-xs text-[var(--link)] hover:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-[var(--ring)]">
            Abstract
          </a>
          <span className="text-xs text-[var(--muted-foreground)]">·</span>
          {paper.pdf_url ? (
            <a href={paper.pdf_url} target="_blank" rel="noreferrer" aria-label={`PDF for ${paper.title} (opens in a new tab)`} className="-my-2 rounded-sm px-1 py-2 text-xs text-[var(--link)] hover:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-[var(--ring)]">
              PDF
            </a>
          ) : (
            <span className="text-xs text-[var(--muted-foreground)]">PDF unavailable</span>
          )}
        </div>
      </div>
      <p className="mt-[10px] text-sm leading-relaxed text-[var(--foreground)]">{paper.summary}</p>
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
      <CitationPanel paper={paper} />
    </div>
  );
}

function PaperRow({ paper, index }: { paper: Paper; index: number }) {
  const open = useApp((s) => s.expandedPapers.includes(paper.arxiv_id));
  const toggle = useApp((s) => s.togglePaper);
  return (
    <Collapsible
      open={open}
      onOpenChange={() => toggle(paper.arxiv_id)}
      className="overflow-hidden rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)]"
    >
      <CollapsibleTrigger
        className={`flex w-full items-center gap-[10px] px-3 py-[11px] transition-colors duration-150 hover:bg-[var(--accent)] ${focusRing}`}
      >
        <CollapsibleIndicator className="grid size-3 shrink-0 place-items-center" />
        <span className={`shrink-0 ${eyebrow}`}>{index + 1}</span>
        <span title={paper.title} className="min-w-0 flex-1 truncate text-left text-sm text-[var(--foreground)]">
          {paper.title}
        </span>
        {paper.status !== "unreviewed" && (
          <span className="shrink-0 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
            {paper.status}
          </span>
        )}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <PaperBody paper={paper} index={index} />
      </CollapsibleContent>
    </Collapsible>
  );
}

export function PapersTab() {
  const run = useApp(selectCurrentRun);
  const download = useApp((s) => s.downloadBibtex);
  const searching = useApp((s) => s.isThinking && s.stage >= 0);

  if (searching && (!run || run.papers.length === 0)) {
    return (
      <div role="status" aria-busy="true" aria-label="Searching for papers" className="grid gap-2">
        <p className="mb-2 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
          Finding and ranking papers…
        </p>
        {[0, 1, 2, 3, 4].map((i) => (
          <div
            key={i}
            className="h-[52px] animate-pulse rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)]"
            style={{ animationDelay: `${i * 120}ms`, opacity: 1 - i * 0.12 }}
          />
        ))}
      </div>
    );
  }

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
          Run a research question to populate the ranked evidence set.
        </p>
      </div>
    );
  }

  const kept = run.papers.filter((p) => p.status === "keep").length;
  return (
    <div className="flex w-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
        <p className="text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
          {run.papers.length} papers · ranked evidence set · {kept} kept
        </p>
        <button onClick={download} className={textBtn}>
          <Download className="h-[14px] w-[14px]" />
          <span>Download BibTeX</span>
        </button>
      </div>
      <div className="flex flex-col gap-3">
        {run.papers.map((paper, i) => (
          <PaperRow key={paper.arxiv_id} paper={paper} index={i} />
        ))}
      </div>
    </div>
  );
}

import { lazy, Suspense } from "react";
import { Alert, AlertContent, AlertDescription, AlertIcon, AlertTitle } from "@/components/motion/alert";
import { AnimatedNumber } from "@/components/motion/animated-number";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/motion/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/motion/tabs";
import { selectCurrentRun, useApp } from "../store";
import { cn } from "../lib/ui";
import type { Run, TabKey } from "../types";
import { CompareTab } from "./CompareTab";
import { PapersTab } from "./PapersTab";
import { SettingsPopover } from "./SettingsPopover";

// The force-graph library is large; load it only when the tab is opened.
const GraphTab = lazy(() => import("./GraphTab").then((m) => ({ default: m.GraphTab })));

const TABS: { key: TabKey; label: string }[] = [
  { key: "papers", label: "Papers" },
  { key: "graph", label: "Concept graph" },
  { key: "compare", label: "Compare" },
];

function StatusBanner({ status, detail }: { status: Run["search_status"]; detail?: string }) {
  if (status === "success") return null;
  const copy = {
    search_error: { variant: "destructive", title: "Search failed", text: "No papers came back. Ask again, or check the source errors below." },
    partial_results: { variant: "warning", title: "Some sources failed", text: "These results may be incomplete." },
    no_results: { variant: "info", title: "No papers found", text: "Try different keywords." },
  } as const;
  const c = copy[status];
  return (
    <Alert variant={c.variant} className="mb-2 shrink-0 rounded-[var(--radius-lg)] border border-[var(--border)]">
      <AlertIcon />
      <AlertContent>
        <AlertTitle>{c.title}</AlertTitle>
        <AlertDescription>
          {c.text}
          {detail ? ` ${detail}` : ""}
        </AlertDescription>
      </AlertContent>
    </Alert>
  );
}

function RunSelector() {
  const runs = useApp((s) => s.runs);
  const selected = useApp((s) => selectCurrentRun(s)?.id ?? "");
  const selectRun = useApp((s) => s.selectRun);
  if (runs.length < 2) return null;
  return (
    <div className="mb-2 flex items-center gap-2 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)] p-2">
      <span className="shrink-0 text-xs font-medium uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
        Search Run:
      </span>
      <Select value={selected} onValueChange={selectRun} className="min-w-0 flex-1">
        <SelectTrigger className="h-8 w-full text-xs">
          <SelectValue placeholder="Choose a run" />
        </SelectTrigger>
        <SelectContent>
          {runs.map((r) => {
            const q = r.query || "Untitled search";
            return (
              <SelectItem key={r.id} value={r.id}>
                {`${q.length <= 35 ? q : `${q.slice(0, 34)}…`} (${r.timestamp})`}
              </SelectItem>
            );
          })}
        </SelectContent>
      </Select>
    </div>
  );
}

function RunStrip() {
  const run = useApp(selectCurrentRun);
  // search_error joins one "<Source name>: reason" segment per failed source with "; " (backend/tools.py).
  const failedSources = new Set(
    (run?.search_error ?? "")
      .split("; ")
      .map((part) => Object.keys(run?.source_counts ?? {}).find((name) => part.startsWith(`${name}:`)))
      .filter((name): name is string => Boolean(name)),
  );
  const strip =
    "flex items-center justify-between gap-3 border-y border-[var(--border)] py-[9px] text-xs uppercase tracking-[0.07em] text-[var(--muted-foreground)]";
  return (
    <div className="flex shrink-0 flex-col">
      {run && <StatusBanner status={run.search_status} detail={run.search_error} />}
      <RunSelector />
      {run?.source_counts && Object.keys(run.source_counts).length > 0 && (
        <ul aria-label="Results per source, before merging" className="flex flex-wrap gap-1.5 pb-2">
          {Object.entries(run.source_counts).map(([name, n]) => (
            <li
              key={name}
              className={cn(
                "rounded-full border px-2.5 py-[3px] text-xs tabular-nums",
                n === 0
                  ? "border-dashed border-[var(--border)] text-[var(--muted-foreground)]"
                  : "border-[var(--border)] bg-[var(--card)] text-[var(--foreground)]",
              )}
            >
              {name} <span className="text-[var(--muted-foreground)]">{n > 0 ? n : failedSources.has(name) ? "failed" : "no results"}</span>
            </li>
          ))}
        </ul>
      )}
      {run ? (
        <div className={strip}>
          <span className="min-w-0 truncate tabular-nums">
            <strong className="font-normal text-[var(--foreground)]"><AnimatedNumber value={run.papers.length} duration={0.6} startOnView={false} /></strong>
            <span> papers</span>
            {run.nodes.length > 0 ? (
              <>
                <span> · </span>
                <strong className="font-normal text-[var(--foreground)]"><AnimatedNumber value={run.nodes.length} duration={0.6} startOnView={false} /></strong>
                <span> nodes · </span>
                <strong className="font-normal text-[var(--foreground)]"><AnimatedNumber value={run.edges.length} duration={0.6} startOnView={false} /></strong>
                <span> edges</span>
              </>
            ) : (
              <span> · no graph yet</span>
            )}
          </span>
          <span className="shrink-0">{run.timestamp}</span>
        </div>
      ) : (
        <div className={strip}>
          <span>no active research run</span>
          <span>waiting</span>
        </div>
      )}
    </div>
  );
}

function TabBar() {
  const active = useApp((s) => s.activeTab);
  const select = useApp((s) => s.selectTab);
  return (
    <Tabs<TabKey> value={active} onValueChange={select} variant="underline" className="shrink-0">
      <TabsList className="border-b border-[var(--border)]">
        {TABS.map((t) => (
          <TabsTrigger key={t.key} value={t.key}>
            {t.label}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  );
}

export function WorkspaceRail() {
  const tab = useApp((s) => s.activeTab);
  return (
    <section id="workspace" tabIndex={-1} className="flex w-full min-w-0 flex-1 flex-col outline-none min-[900px]:h-full min-[900px]:min-h-0 min-[900px]:w-[70%]">
      <div className="flex h-12 shrink-0 items-center justify-between gap-3 pb-3">
        <h2 className="text-sm font-medium tracking-[-0.01em] text-[var(--foreground)]">
          Research workspace
        </h2>
        <div className="flex items-center gap-3">
          <span className="hidden text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)] min-[640px]:block">
            papers · graph · comparison
          </span>
          <SettingsPopover />
        </div>
      </div>
      <RunStrip />
      <TabBar />
      <div className="ra-scroll -mr-3 min-h-0 flex-1 py-4 pr-3 min-[900px]:overflow-y-auto">
        {tab === "papers" && <PapersTab />}
        {tab === "graph" && (
          <Suspense fallback={null}>
            <GraphTab />
          </Suspense>
        )}
        {tab === "compare" && <CompareTab />}
      </div>
    </section>
  );
}

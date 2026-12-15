import { Columns3 } from "lucide-react";
import { useMemo, useState } from "react";
import { useApp } from "../store";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/motion/select";
import { insetPanel } from "../lib/ui";
import type { Run } from "../types";

interface Ref { arxiv_id: string; title: string }

function RunSelect({ label, value, runs, onChange }: {
  label: string; value: Run; runs: Run[]; onChange: (id: string) => void;
}) {
  return (
    <div className="w-full min-w-0">
      <label className="mb-2 block text-xs uppercase tracking-[0.1em] text-[var(--muted-foreground)]">
        {label}
      </label>
      <Select value={value.id} onValueChange={onChange} className="w-full">
        <SelectTrigger className="h-9 w-full text-sm">
          <SelectValue placeholder="Choose a run" />
        </SelectTrigger>
        <SelectContent>
          {runs.map((r) => {
            const q = r.query || "untitled run";
            return (
              <SelectItem key={r.id} value={r.id}>
                {`${q.length <= 38 ? q : `${q.slice(0, 37)}…`} (${r.timestamp})`}
              </SelectItem>
            );
          })}
        </SelectContent>
      </Select>
      <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-[var(--muted-foreground)]">
        {value.query}
      </p>
    </div>
  );
}

function Metric({ label, value, accent }: { label: string; value: number; accent: string }) {
  return (
    <div className="w-full rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] px-3 py-[12px]">
      <p className="text-xs uppercase tracking-[0.1em] text-[var(--muted-foreground)]">{label}</p>
      <p className={`mt-1 text-2xl ${accent}`}>{value}</p>
    </div>
  );
}

function RefList({ title, papers, empty }: { title: string; papers: Ref[]; empty: string }) {
  return (
    <div className={insetPanel}>
      <p className="px-3 py-[9px] text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
        {title}
      </p>
      {papers.length > 0 ? (
        <div className="border-t border-[var(--border)]">
          {papers.map((p) => (
            <div
              key={p.arxiv_id}
              className="flex items-start gap-3 border-t border-[var(--border)] px-3 py-[10px] first:border-t-0"
            >
              <span className="shrink-0 text-xs uppercase tracking-[0.06em] text-[var(--muted-foreground)]">
                {p.arxiv_id}
              </span>
              <span className="min-w-0 flex-1 break-words text-sm leading-snug text-[var(--foreground)]">
                {p.title}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p className="border-t border-[var(--border)] px-3 py-[10px] text-xs leading-relaxed text-[var(--muted-foreground)]">
          {empty}
        </p>
      )}
    </div>
  );
}

function Empty() {
  return (
    <div className="ra-dotgrid flex min-h-[260px] flex-col items-center justify-center rounded-[var(--radius-xl)] border border-dashed border-[var(--border)] p-8 text-center">
      <div className="mx-auto mb-4 grid h-11 w-11 place-items-center rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)]">
        <Columns3 className="h-[18px] w-[18px] text-[var(--muted-foreground)]" />
      </div>
      <p className="mb-2 text-lg tracking-[-0.02em] text-[var(--foreground)]">Nothing to compare yet.</p>
      <p className="mx-auto max-w-[380px] text-sm leading-relaxed text-[var(--muted-foreground)]">
        Run at least two searches to compare result sets, shared papers, and shared concepts.
      </p>
    </div>
  );
}

export function CompareTab() {
  const runs = useApp((s) => s.runs);
  const [aId, setA] = useState("");
  const [bId, setB] = useState("");

  const pair = useMemo(() => {
    if (runs.length < 2) return null;
    const a = runs.find((r) => r.id === aId) ?? runs[0];
    const b =
      runs.find((r) => r.id === bId && r.id !== a.id) ??
      [...runs].reverse().find((r) => r.id !== a.id)!;
    return { a, b };
  }, [runs, aId, bId]);

  const diff = useMemo(() => {
    if (!pair) return null;
    const refs = (r: Run): Ref[] => r.papers.map(({ arxiv_id, title }) => ({ arxiv_id, title }));
    const idsA = new Set(pair.a.papers.map((p) => p.arxiv_id));
    const idsB = new Set(pair.b.papers.map((p) => p.arxiv_id));
    const conceptsB = new Set(pair.b.concepts);
    return {
      shared: refs(pair.a).filter((p) => idsB.has(p.arxiv_id)),
      onlyA: refs(pair.a).filter((p) => !idsB.has(p.arxiv_id)),
      onlyB: refs(pair.b).filter((p) => !idsA.has(p.arxiv_id)),
      concepts: pair.a.concepts.filter((c) => conceptsB.has(c)).sort(),
    };
  }, [pair]);

  if (!pair || !diff) return <Empty />;
  return (
    <div className="flex w-full min-w-0 flex-col">
      <div className="grid w-full grid-cols-1 gap-4 min-[640px]:grid-cols-2">
        <RunSelect label="Run A" value={pair.a} runs={runs} onChange={setA} />
        <RunSelect label="Run B" value={pair.b} runs={runs} onChange={setB} />
      </div>
      <div className="mt-4 grid w-full grid-cols-1 gap-3 min-[520px]:grid-cols-3">
        <Metric label="Shared papers" value={diff.shared.length} accent="text-[var(--graph-paper)]" />
        <Metric label="Unique to A" value={diff.onlyA.length} accent="text-[var(--foreground)]" />
        <Metric label="Unique to B" value={diff.onlyB.length} accent="text-[var(--foreground)]" />
      </div>
      <div className="mt-4">
        <RefList title="Papers in both" papers={diff.shared} empty="No papers overlap between these runs." />
      </div>
      <div className="mt-3 grid w-full grid-cols-1 gap-3 min-[900px]:grid-cols-2">
        <RefList title="Unique to run A" papers={diff.onlyA} empty="Every paper in run A also appears in run B." />
        <RefList title="Unique to run B" papers={diff.onlyB} empty="Every paper in run B also appears in run A." />
      </div>
      <div className="mt-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] p-3">
        <p className="mb-[10px] text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
          Shared concepts · {diff.concepts.length}
        </p>
        {diff.concepts.length > 0 ? (
          <div className="flex flex-wrap items-center gap-2">
            {diff.concepts.map((c) => (
              <span
                key={c}
                className="w-fit whitespace-nowrap rounded-full border border-[var(--border)] bg-[var(--card)] px-[9px] py-[3px] text-xs text-[var(--graph-concept)]"
              >
                {c}
              </span>
            ))}
          </div>
        ) : (
          <p className="text-xs leading-relaxed text-[var(--muted-foreground)]">
            These two runs share no concepts.
          </p>
        )}
      </div>
    </div>
  );
}

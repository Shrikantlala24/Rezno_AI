import { Download, Maximize2, Minimize2, Share2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D, { type ForceGraphMethods } from "react-force-graph-2d";
import { Tooltip } from "@/components/motion/tooltip";
import { selectCurrentRun, useApp } from "../store";
import { cn, emptyIcon, iconBtnSm } from "../lib/ui";
import type { GraphEdge, GraphNode } from "../types";

const PAPER = "#1a7a6e";
const CONCEPT = "#7c5cbf";
const MENTIONS = "rgba(26,122,110,0.5)";
const SIMILAR = "rgba(124,92,191,0.4)";

interface FGNode extends GraphNode {
  name: string;
  val: number;
  x?: number;
  y?: number;
  fx?: number;
  fy?: number;
}
interface FGLink { source: string; target: string; type: GraphEdge["type"] }

type Layout = "force" | "radial";

const caption = "text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]";

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width: Math.floor(width), height: Math.floor(height) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size] as const;
}

function ToolbarSegment({ value, current, onSelect, children }: {
  value: Layout; current: Layout; onSelect: (v: Layout) => void; children: string;
}) {
  return (
    <button
      onClick={() => onSelect(value)}
      className={cn(
        "h-[26px] rounded-full px-3 text-xs uppercase tracking-[0.08em] transition-colors duration-150",
        current === value
          ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
          : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]",
      )}
    >
      {children}
    </button>
  );
}

function LegendChip({ label, color, active, onClick }: {
  label: string; color: string; active: boolean; onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex h-7 w-fit items-center gap-2 rounded-full border border-[var(--border)] px-[10px] text-xs uppercase tracking-[0.08em] transition-colors duration-150 focus-visible:outline-hidden focus-visible:ring-[3px] focus-visible:ring-[var(--ring)]",
        active
          ? "bg-[var(--card)] text-[var(--foreground)] hover:bg-[var(--accent)]"
          : "bg-[var(--secondary)] text-[var(--muted-foreground)] line-through hover:text-[var(--foreground)]",
      )}
    >
      <span className="h-[2px] w-4 rounded-full" style={{ background: color }} />
      <span>{label}</span>
    </button>
  );
}

export function GraphTab() {
  const run = useApp(selectCurrentRun);
  const [layout, setLayout] = useState<Layout>("force");
  const [fullscreen, setFullscreen] = useState(false);
  const [showMentions, setShowMentions] = useState(true);
  const [showSimilar, setShowSimilar] = useState(true);
  const [selectedId, setSelectedId] = useState("");
  const [hoverId, setHoverId] = useState("");
  const fg = useRef<ForceGraphMethods<FGNode, FGLink> | undefined>(undefined);
  const [frame, size] = useSize<HTMLDivElement>();

  const runId = run?.id;
  // Node objects are mutated by the simulation, so keep them stable per run.
  const nodes = useMemo<FGNode[]>(() => {
    if (!run) return [];
    const deg = new Map<string, number>();
    for (const e of run.edges) {
      deg.set(e.source, (deg.get(e.source) ?? 0) + 1);
      deg.set(e.target, (deg.get(e.target) ?? 0) + 1);
    }
    return run.nodes.map((n) => ({ ...n, name: n.label, val: Math.max(1, deg.get(n.id) ?? 0) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  const edges = useMemo(
    () => (run?.edges ?? []).filter((e) => (e.type === "SIMILAR_TO" ? showSimilar : showMentions)),
    [run, showMentions, showSimilar],
  );
  const links = useMemo<FGLink[]>(
    () => edges.map((e) => ({ source: e.source, target: e.target, type: e.type })),
    [edges],
  );
  const graphData = useMemo(() => ({ nodes, links }), [nodes, links]);

  const neighbors = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of edges) {
      (m.get(e.source) ?? m.set(e.source, new Set()).get(e.source)!).add(e.target);
      (m.get(e.target) ?? m.set(e.target, new Set()).get(e.target)!).add(e.source);
    }
    return m;
  }, [edges]);

  // Reset view state whenever a different run is shown.
  useEffect(() => {
    setSelectedId("");
    setLayout("force");
  }, [runId]);

  // Radial layout pins papers on an inner ring and concepts on an outer ring.
  useEffect(() => {
    const papers = nodes.filter((n) => n.type === "paper");
    const concepts = nodes.filter((n) => n.type !== "paper");
    const place = (list: FGNode[], r: number, offset: number) =>
      list.forEach((n, i) => {
        const a = offset + (2 * Math.PI * i) / Math.max(1, list.length);
        if (layout === "radial") {
          n.fx = Math.cos(a) * r * 1.35;
          n.fy = Math.sin(a) * r;
        } else {
          n.fx = undefined;
          n.fy = undefined;
        }
      });
    place(papers, 90, 0);
    place(concepts, 190, Math.PI / Math.max(1, concepts.length));
    fg.current?.d3ReheatSimulation();
    const t = setTimeout(() => fg.current?.zoomToFit(400, 40), 500);
    return () => clearTimeout(t);
  }, [layout, nodes, fullscreen]);

  const selected = nodes.find((n) => n.id === selectedId);
  const focusId = selectedId || hoverId;
  const isDim = useCallback(
    (id: string) => !!focusId && id !== focusId && !neighbors.get(focusId)?.has(id),
    [focusId, neighbors],
  );

  const onNodeClick = useCallback((node: FGNode) => {
    setSelectedId((cur) => (cur === node.id ? "" : node.id));
    if (node.type === "paper") {
      const url = node.pdf_url || node.abs_url;
      if (url) window.open(url, "_blank", "noopener");
    }
  }, []);

  const download = () => {
    const canvas = frame.current?.querySelector("canvas");
    if (!canvas) return;
    const out = document.createElement("canvas");
    out.width = canvas.width;
    out.height = canvas.height;
    const ctx = out.getContext("2d")!;
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--card") || "#fff";
    ctx.fillRect(0, 0, out.width, out.height);
    ctx.drawImage(canvas, 0, 0);
    Object.assign(document.createElement("a"), {
      href: out.toDataURL("image/png"),
      download: "concept-graph.png",
    }).click();
  };

  if (!run || nodes.length === 0) {
    return (
      <div className="ra-dotgrid flex min-h-[260px] flex-col items-center justify-center rounded-[var(--radius-xl)] border border-dashed border-[var(--border)] p-8 text-center">
        <div className={emptyIcon}>
          <Share2 className="h-[18px] w-[18px] text-[var(--muted-foreground)]" />
        </div>
        <p className="mb-2 text-lg tracking-[-0.02em] text-[var(--foreground)]">
          The concept graph appears after a search.
        </p>
        <p className="mx-auto max-w-[380px] text-sm leading-relaxed text-[var(--muted-foreground)]">
          Paper and concept nodes are mapped once a run completes.
        </p>
      </div>
    );
  }

  const paperCount = nodes.filter((n) => n.type === "paper").length;
  return (
    <div
      className={cn(
        fullscreen
          ? "fixed inset-3 z-50 flex flex-col overflow-hidden rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--background)] p-4 shadow-[var(--shadow-float)]"
          : "flex w-full min-w-0 flex-col",
      )}
    >
      <p className={`shrink-0 pb-3 ${caption}`}>
        {paperCount} papers · {nodes.length - paperCount} concepts · {edges.length} edges — click a
        paper node to open its PDF
      </p>
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-4 pb-3">
        <div className="flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--secondary)] p-[3px]">
          <ToolbarSegment value="force" current={layout} onSelect={setLayout}>Force</ToolbarSegment>
          <ToolbarSegment value="radial" current={layout} onSelect={setLayout}>Radial</ToolbarSegment>
        </div>
        <div className="flex flex-wrap items-center gap-[6px]">
          <Tooltip content="Download graph" side="top">
            <button onClick={download} aria-label="Download graph" className={iconBtnSm}>
              <Download className="h-[14px] w-[14px]" />
            </button>
          </Tooltip>
          <Tooltip content={fullscreen ? "Exit fullscreen" : "Fullscreen"} side="top">
            <button
              onClick={() => setFullscreen((f) => !f)}
              aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen"}
              className={iconBtnSm}
            >
              {fullscreen ? <Minimize2 className="h-[14px] w-[14px]" /> : <Maximize2 className="h-[14px] w-[14px]" />}
            </button>
          </Tooltip>
        </div>
      </div>

      <div
        ref={frame}
        className={cn(
          "relative w-full min-w-[300px] overflow-hidden rounded-[var(--radius-xl)] border border-[var(--border)] bg-[var(--card)]",
          fullscreen ? "min-h-0 flex-1" : "h-[clamp(320px,calc(100dvh-420px),620px)] max-[899px]:h-[380px]",
        )}
      >
        {size.width > 0 && (
          <ForceGraph2D<FGNode, FGLink>
            ref={fg}
            graphData={graphData}
            width={size.width}
            height={size.height}
            backgroundColor="rgba(0,0,0,0)"
            nodeRelSize={4}
            nodeVal="val"
            nodeLabel="name"
            nodeColor={(n) => (isDim(n.id) ? (n.type === "paper" ? "rgba(26,122,110,0.2)" : "rgba(124,92,191,0.2)") : n.type === "paper" ? PAPER : CONCEPT)}
            nodeCanvasObjectMode={(n) => (n.id === selectedId ? "after" : undefined)}
            nodeCanvasObject={(n, ctx, scale) => {
              ctx.beginPath();
              ctx.arc(n.x ?? 0, n.y ?? 0, Math.sqrt(n.val) * 4 + 3, 0, 2 * Math.PI);
              ctx.lineWidth = 2 / scale;
              ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--foreground") || "#000";
              ctx.stroke();
            }}
            linkColor={(l) => (l.type === "SIMILAR_TO" ? SIMILAR : MENTIONS)}
            linkWidth={1.5}
            linkDirectionalParticles={2}
            linkDirectionalParticleSpeed={0.005}
            cooldownTicks={120}
            onNodeClick={onNodeClick}
            onNodeHover={(n) => setHoverId(n?.id ?? "")}
            onBackgroundClick={() => setSelectedId("")}
            onEngineStop={() => fg.current?.zoomToFit(400, 40)}
          />
        )}
      </div>

      {selected && (
        <div className="mt-3 flex shrink-0 items-start justify-between gap-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)] p-3">
          <div className="min-w-0 flex-1">
            <p className="text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
              {selected.type} node · {neighbors.get(selected.id)?.size ?? 0} connections
            </p>
            <p className="mt-1 break-words text-sm leading-snug text-[var(--foreground)]">{selected.label}</p>
            {selected.type === "paper" && (
              <div className="mt-2 flex flex-wrap items-center gap-3">
                {selected.abs_url && (
                  <a href={selected.abs_url} target="_blank" rel="noreferrer" className="text-xs text-[var(--link)] hover:underline">
                    Abstract
                  </a>
                )}
                {selected.pdf_url && (
                  <a href={selected.pdf_url} target="_blank" rel="noreferrer" className="text-xs text-[var(--link)] hover:underline">
                    PDF
                  </a>
                )}
                <span className="text-xs text-[var(--muted-foreground)]">{selected.id}</span>
              </div>
            )}
          </div>
          <Tooltip content="Clear selection" side="top">
            <button onClick={() => setSelectedId("")} aria-label="Clear selection" className={iconBtnSm}>
              <X className="h-[14px] w-[14px]" />
            </button>
          </Tooltip>
        </div>
      )}

      <div className="mt-3 flex shrink-0 flex-wrap items-center gap-4 border-t border-[var(--border)] pt-3">
        <div className={`flex w-fit items-center gap-2 ${caption}`}>
          <span className="h-[11px] w-[11px] rounded-full" style={{ background: PAPER }} />
          <span>papers</span>
        </div>
        <div className={`flex w-fit items-center gap-2 ${caption}`}>
          <span className="h-[9px] w-[9px] rounded-full" style={{ background: CONCEPT }} />
          <span>concepts</span>
        </div>
        <LegendChip label="mentions" color={PAPER} active={showMentions} onClick={() => setShowMentions((v) => !v)} />
        <LegendChip label="similar" color={CONCEPT} active={showSimilar} onClick={() => setShowSimilar((v) => !v)} />
      </div>
    </div>
  );
}

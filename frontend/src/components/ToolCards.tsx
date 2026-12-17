import { Check, ChevronRight, TriangleAlert } from "lucide-react";
import { useApp } from "../store";
import { cn, focusRing, spinner } from "../lib/ui";
import type { ToolCall } from "../types";

const STATUS_TEXT = { running: "Running", done: "Done", error: "Failed" } as const;

function StatusIcon({ status }: { status: ToolCall["status"] }) {
  return (
    <>
      {status === "running" ? (
        <span aria-hidden className={`size-[14px] shrink-0 ${spinner}`} />
      ) : status === "error" ? (
        <TriangleAlert aria-hidden className="size-[14px] shrink-0 text-[var(--destructive,#ef4444)]" />
      ) : (
        <Check aria-hidden className="size-[14px] shrink-0 text-[var(--muted-foreground)]" />
      )}
      <span className="sr-only">{STATUS_TEXT[status]}: </span>
    </>
  );
}

function Row({ tool }: { tool: ToolCall }) {
  const open = useApp((s) => s.openArtifact);
  const canOpen = Boolean(tool.artifact_id) && tool.status !== "running";
  const text = tool.query ?? tool.detail;
  const pill = tool.count !== undefined ? `${tool.count} papers` : tool.query ? tool.detail : undefined;
  const body = (
    <>
      <StatusIcon status={tool.status} />
      <span className={cn("text-sm text-[var(--foreground)]", "min-w-0 truncate", text ? "max-w-[55%] shrink-0" : "flex-1")}>{tool.label}</span>
      {text && (
        <span title={text} className="min-w-0 flex-1 truncate text-xs text-[var(--muted-foreground)]">
          {text}
        </span>
      )}
      {pill && (
        <span className="shrink-0 rounded-full border border-[var(--border)] bg-[var(--secondary)] px-2 py-[2px] text-xs tabular-nums text-[var(--muted-foreground)]">
          {pill}
        </span>
      )}
      {canOpen && <ChevronRight aria-hidden className="size-[14px] shrink-0 text-[var(--muted-foreground)]" />}
    </>
  );
  const base =
    "flex w-full items-center gap-2 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-left";
  return canOpen ? (
    <button
      type="button"
      onClick={() => open(tool.artifact_id!, tool.view)}
      aria-label={`${tool.label}${text ? `: ${text}` : ""}. Open in the workspace`}
      className={cn(base, "transition-colors duration-150 hover:bg-[var(--accent)]", focusRing)}
    >
      {body}
    </button>
  ) : (
    <div className={base}>{body}</div>
  );
}

/** What the agent did, one card per step. Cards that made a paper table open it on click. */
export function ToolCards({ tools }: { tools: ToolCall[] | undefined }) {
  if (!tools?.length) return null;
  return (
    <ul aria-label="Agent steps" className="grid w-full gap-1.5">
      {tools.map((t) => (
        <li key={t.id} className="min-w-0">
          <Row tool={t} />
        </li>
      ))}
    </ul>
  );
}

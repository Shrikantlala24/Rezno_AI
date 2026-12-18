import { ArrowUpRight } from "lucide-react";
import { ToolResult, type ToolResultStatus } from "@/components/agents/tool-result";
import { useApp } from "../store";
import { cn, focusRing } from "../lib/ui";
import type { ToolCall } from "../types";

const STATUS: Record<ToolCall["status"], ToolResultStatus> = {
  running: "running",
  done: "success",
  error: "error",
};

function Card({ tool }: { tool: ToolCall }) {
  const open = useApp((s) => s.openArtifact);
  const canOpen = Boolean(tool.artifact_id) && tool.status !== "running";
  // While running, `detail` is the query; it is shown in the card body, not squeezed into the header.
  const meta = tool.count !== undefined ? `${tool.count} papers` : tool.status === "running" ? undefined : tool.detail;
  const body = tool.output ?? tool.query ?? tool.detail ?? "";
  return (
    <ToolResult
      tool=""
      title={tool.label}
      meta={meta}
      status={STATUS[tool.status]}
      defaultOpen={tool.status === "running"}
      maxHeight={180}
    >
      <div className="grid gap-3">
        {(body || tool.name) && (
          <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-foreground/80">
            {tool.name ? `tool: ${tool.name}\n` : ""}
            {body}
          </pre>
        )}
        {canOpen && (
          <button
            type="button"
            onClick={() => open(tool.artifact_id!, tool.view)}
            className={cn(
              "flex w-fit items-center gap-1 rounded-full border border-border bg-card px-3 py-1 text-xs text-foreground transition-colors hover:bg-accent",
              focusRing,
            )}
          >
            {tool.view === "graph" ? "Open concept graph" : "Open paper table"}
            <ArrowUpRight aria-hidden className="size-3" />
          </button>
        )}
      </div>
    </ToolResult>
  );
}

/** What the agent did, one expandable card per step. */
export function ToolCards({ tools }: { tools: ToolCall[] | undefined }) {
  if (!tools?.length) return null;
  return (
    <ul aria-label="Agent steps" className="grid w-full gap-0.5">
      {tools.map((t) => (
        <li key={t.id} className="min-w-0">
          <Card tool={t} />
        </li>
      ))}
    </ul>
  );
}

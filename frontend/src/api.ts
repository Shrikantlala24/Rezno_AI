import type { CitationEntry, Paper, Run, Settings, ToolCall, TurnResult } from "./types";

export interface AgentPayload {
  thread_id: string;
  /** A new question, or `resume` to answer an approval the agent is waiting on. */
  question?: string;
  resume?: "allow" | "always" | "deny";
  settings: Pick<Settings, "per_query" | "top_k" | "response_length" | "allow_web" | "sources">;
}

interface StreamHandlers {
  onProgress: (line: string) => void;
  onTool: (event: Partial<ToolCall> & { id: string }) => void;
  onArtifact: (run: Run) => void;
  signal?: AbortSignal;
}

/**
 * POST one agent turn and read its Server-Sent Events:
 * progress, tool (a step started or finished), artifact (a paper table), then result | error.
 */
export async function streamAgent(
  payload: AgentPayload,
  { onProgress, onTool, onArtifact, signal }: StreamHandlers,
): Promise<TurnResult> {
  const res = await fetch("/api/agent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`API error ${res.status}`);

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let result: TurnResult | null = null;

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let split: number;
    while ((split = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, split);
      buffer = buffer.slice(split + 2);
      const event = /^event: (.+)$/m.exec(frame)?.[1];
      const data = /^data: (.+)$/m.exec(frame)?.[1];
      if (!event || !data) continue;
      const body = JSON.parse(data);
      if (event === "progress") onProgress(body.line);
      else if (event === "tool") onTool(body);
      else if (event === "artifact") onArtifact(body.artifact as Run);
      else if (event === "result") result = body as TurnResult;
      else if (event === "error") throw new Error(body.detail);
    }
  }
  if (!result) throw new Error("The connection closed before an answer arrived.");
  return result;
}

export async function fetchCitations(arxivId: string): Promise<CitationEntry[]> {
  const res = await fetch(`/api/citations/${arxivId}`);
  if (!res.ok) throw new Error(`Citation lookup failed (${res.status})`);
  return res.json();
}

export async function fetchBibtex(papers: Paper[]): Promise<string> {
  const res = await fetch("/api/bibtex", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ papers }),
  });
  if (!res.ok) throw new Error(`BibTeX export failed (${res.status})`);
  return res.text();
}

export type { Run };

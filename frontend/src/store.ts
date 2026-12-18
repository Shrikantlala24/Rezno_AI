import { create } from "zustand";
import { persist } from "zustand/middleware";
import { fetchBibtex, fetchCitations, streamAgent } from "./api";
import type {
  CitationEntry,
  Message,
  Paper,
  ResponseLength,
  Run,
  ScreenStatus,
  Settings,
  Source,
  TabKey,
  ToolCall,
  TurnResult,
} from "./types";

const MAX_RUNS = 10;
const uid = () => crypto.randomUUID().replaceAll("-", "");

const toggle = (list: string[], id: string) =>
  list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

export const MAX_RUNS_STORED = MAX_RUNS;

// arXiv ids, plus the "s2-…" / "oa-…" ids the backend gives papers that have no arXiv id.
const ID = String.raw`(?:(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7})(?:v\d+)?|(?:s2|oa)-[A-Za-z0-9]+)`;
/** Matches "[id]" and grouped "[id1, id2]" citation markers. */
export const CITATION_MARKER = new RegExp(String.raw`\[(${ID}(?:\s*[,;]\s*${ID})*)\]`, "g");

/** Papers the answer actually cites, in order of first appearance. */
function sourcesFor(content: string, claims: { arxiv_id: string }[], pool: Paper[]): Source[] {
  const order: string[] = [];
  for (const m of content.matchAll(CITATION_MARKER))
    for (const id of m[1].split(/\s*[,;]\s*/)) if (!order.includes(id)) order.push(id);
  for (const c of claims) if (!order.includes(c.arxiv_id)) order.push(c.arxiv_id);
  return order.flatMap((id) => {
    const p = pool.find((x) => x.arxiv_id === id);
    return p ? [{ id, title: p.title, url: p.abs_url }] : [];
  });
}

export interface Toast {
  id: string;
  title: string;
  status: "neutral" | "success" | "error";
  duration: number;
}

let controller: AbortController | null = null;

interface AppState {
  // persisted session
  messages: Message[];
  runs: Run[];
  selectedRunId: string;
  settings: Settings;
  dark: boolean;
  /** Server-side conversation id; the agent remembers the chat under it. */
  threadId: string;

  // ephemeral UI
  /** On narrow screens the workspace opens as a drawer over the chat. */
  workspaceOpen: boolean;
  activeTab: TabKey;
  isThinking: boolean;
  thinkingLabel: string;
  thinkingOpen: boolean;
  progressLog: string[];
  /** Steps the agent is taking right now (and has finished) this turn. */
  liveTools: ToolCall[];
  expandedPapers: string[];
  expandedCitations: string[];
  fetchingCitations: string[];
  fetchedCitations: string[];
  citationsByPaper: Record<string, CitationEntry[]>;
  showCitationIds: boolean;
  toasts: Toast[];
  thinkingSince: number;

  submit: (question: string) => Promise<void>;
  stop: () => void;
  retry: (messageId: string) => Promise<void>;
  resolveApproval: (messageId: string, decision: "once" | "always" | "deny") => Promise<void>;
  dismissToast: (id: string) => void;
  setSetting: <K extends keyof Settings>(key: K, value: Settings[K]) => void;
  setResponseLength: (v: ResponseLength) => void;
  toggleTheme: () => void;
  selectTab: (tab: TabKey) => void;
  selectRun: (id: string) => void;
  /** Open a paper table (or its graph) from a chat card. */
  openArtifact: (id: string, view?: "graph") => void;
  setWorkspaceOpen: (open: boolean) => void;
  toggleThinking: () => void;
  togglePaper: (id: string) => void;
  toggleCitations: (id: string) => void;
  toggleCitationIds: () => void;
  setStatus: (arxivId: string, status: ScreenStatus) => void;
  setNote: (arxivId: string, note: string) => void;
  fetchCitationsFor: (arxivId: string) => Promise<void>;
  addCitationPaper: (sourceId: string, index: number) => void;
  downloadBibtex: (ids?: string[]) => Promise<void>;
  /** Drop all but the newest runs to make room for new searches. */
  freeUpRuns: (keep?: number) => void;
  clearSession: () => void;
  notify: (text: string, status?: Toast["status"]) => void;
}

export const useApp = create<AppState>()(
  persist(
    (set, get) => {
      const currentRun = (): Run | undefined => {
        const { runs, selectedRunId } = get();
        return runs.find((r) => r.id === selectedRunId) ?? runs[runs.length - 1];
      };
      const patchRun = (fn: (run: Run) => Run) => {
        const cur = currentRun();
        if (!cur) return;
        set((s) => ({ runs: s.runs.map((r) => (r.id === cur.id ? fn(r) : r)) }));
      };

      return {
        messages: [],
        runs: [],
        selectedRunId: "",
        settings: { per_query: 40, top_k: 20, num_queries: 4, response_length: "standard", allow_web: false, sources: ["arxiv", "semantic_scholar", "openalex"] },
        dark: false,
        threadId: uid(),

        workspaceOpen: false,
        activeTab: "papers",
        isThinking: false,
        thinkingLabel: "Thinking…",
        thinkingOpen: true,
        progressLog: [],
        liveTools: [],
        expandedPapers: [],
        expandedCitations: [],
        fetchingCitations: [],
        fetchedCitations: [],
        citationsByPaper: {},
        showCitationIds: false,
        toasts: [],
        thinkingSince: 0,

        notify: (title, status = "neutral") =>
          set((s) => ({
            toasts: [...s.toasts, { id: uid(), title, status, duration: 2800 }].slice(-4),
          })),
        dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),

        submit: async (raw) => {
          const question = raw.trim();
          const s = get();
          if (!question) return s.notify("Enter a research question first.");
          if (s.isThinking) return;
          set({ messages: [...s.messages, { id: uid(), role: "user", content: question, claims: [] }] });
          await runTurn(question);
        },

        stop: () => controller?.abort(),

        retry: async (messageId) => {
          const { messages, isThinking } = get();
          const at = messages.findIndex((m) => m.id === messageId);
          const askedAt = messages.slice(0, at).findLastIndex((m) => m.role === "user");
          if (isThinking || askedAt < 0) return;
          await runTurn(messages[askedAt].content);
        },

        resolveApproval: async (messageId, decision) => {
          const { messages, isThinking } = get();
          const at = messages.findIndex((m) => m.id === messageId);
          if (at < 0 || isThinking) return;
          const status = decision === "deny" ? "denied" : "approved";
          set((st) => ({
            messages: st.messages.map((m) =>
              m.id === messageId && m.approval ? { ...m, approval: { ...m.approval, status } } : m,
            ),
            ...(decision === "always" && { settings: { ...st.settings, allow_web: true } }),
          }));
          // The agent is paused on this question; the answer lets it carry on (or skip the search).
          await runTurn("", { resume: decision === "once" ? "allow" : decision });
        },

        setSetting: (key, value) => set((s) => ({ settings: { ...s.settings, [key]: value } })),
        setResponseLength: (v) => set((s) => ({ settings: { ...s.settings, response_length: v } })),
        toggleTheme: () =>
          set((s) => {
            const dark = !s.dark;
            document.documentElement.classList.toggle("dark", dark);
            document.getElementById("theme-color")?.setAttribute("content", dark ? "#000000" : "#ffffff");
            localStorage.setItem("rezno-theme", dark ? "dark" : "light");
            return { dark };
          }),
        selectTab: (activeTab) => set({ activeTab }),
        selectRun: (selectedRunId) =>
          set({ selectedRunId, expandedPapers: [], expandedCitations: [] }),
        openArtifact: (id, view) =>
          set((s) => ({
            selectedRunId: s.runs.some((r) => r.id === id) ? id : s.selectedRunId,
            activeTab: view === "graph" ? "graph" : "papers",
            workspaceOpen: true,
          })),
        setWorkspaceOpen: (workspaceOpen) => set({ workspaceOpen }),
        toggleThinking: () => set((s) => ({ thinkingOpen: !s.thinkingOpen })),
        togglePaper: (id) => set((s) => ({ expandedPapers: toggle(s.expandedPapers, id) })),
        toggleCitations: (id) =>
          set((s) => ({ expandedCitations: toggle(s.expandedCitations, id) })),
        toggleCitationIds: () => set((s) => ({ showCitationIds: !s.showCitationIds })),

        setStatus: (arxivId, status) =>
          patchRun((run) => ({
            ...run,
            papers: run.papers.map((p) => (p.arxiv_id === arxivId ? { ...p, status } : p)),
          })),
        setNote: (arxivId, note) =>
          patchRun((run) => ({
            ...run,
            papers: run.papers.map((p) => (p.arxiv_id === arxivId ? { ...p, note } : p)),
          })),

        fetchCitationsFor: async (arxivId) => {
          if (get().fetchingCitations.includes(arxivId)) return;
          set((s) => ({
            fetchingCitations: [...s.fetchingCitations, arxivId],
            expandedCitations: s.expandedCitations.includes(arxivId)
              ? s.expandedCitations
              : [...s.expandedCitations, arxivId],
          }));
          let entries: CitationEntry[] | null = null;
          try {
            entries = await fetchCitations(arxivId);
          } catch {
            get().notify("Citation lookup failed for this paper.", "error");
          }
          set((s) => ({
            fetchingCitations: s.fetchingCitations.filter((x) => x !== arxivId),
            ...(entries && {
              citationsByPaper: { ...s.citationsByPaper, [arxivId]: entries },
              fetchedCitations: [...new Set([...s.fetchedCitations, arxivId])],
            }),
          }));
        },

        addCitationPaper: (sourceId, index) => {
          const run = currentRun();
          const entry = get().citationsByPaper[sourceId]?.[index];
          if (!run || !entry?.arxiv_id) return;
          if (run.papers.some((p) => p.arxiv_id === entry.arxiv_id))
            return get().notify("That paper is already in this workspace.");
          const source = run.papers.find((p) => p.arxiv_id === sourceId);
          const paper: Paper = {
            arxiv_id: entry.arxiv_id,
            title: entry.title,
            authors: entry.authors.split(",").map((a) => a.trim()).filter(Boolean),
            author_line: entry.authors,
            summary:
              entry.kind === "reference"
                ? "Retrieved via reference citation chaining."
                : "Retrieved via forward citation chaining.",
            published: entry.year,
            pdf_url: "",
            abs_url: `https://arxiv.org/abs/${entry.arxiv_id}`,
            primary_category: "cs.AI",
            relevance_score: Math.round((source?.relevance_score ?? 0) * 0.9 * 1000) / 1000,
            status: "unreviewed",
            note: "",
          };
          patchRun((r) => ({ ...r, papers: [...r.papers, paper] }));
          get().notify(`Added ${entry.arxiv_id} to the workspace.`, "success");
        },

        downloadBibtex: async (ids) => {
          const run = currentRun();
          const papers = ids?.length ? (run?.papers ?? []).filter((p) => ids.includes(p.arxiv_id)) : (run?.papers ?? []);
          if (!run || !papers.length) return get().notify("No papers to export yet.");
          try {
            const text = await fetchBibtex(papers);
            const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
            const a = Object.assign(document.createElement("a"), {
              href: url,
              download: `papers_${run.id}.bib`,
            });
            a.click();
            URL.revokeObjectURL(url);
          } catch {
            get().notify("BibTeX export failed.", "error");
          }
        },

        freeUpRuns: (keep = 3) =>
          set((s) => {
            const runs = s.runs.slice(-keep);
            return {
              runs,
              selectedRunId: runs.some((r) => r.id === s.selectedRunId) ? s.selectedRunId : (runs.at(-1)?.id ?? ""),
              expandedPapers: [],
              expandedCitations: [],
            };
          }),

        clearSession: () =>
          set({
            messages: [],
            runs: [],
            selectedRunId: "",
            threadId: uid(),
            progressLog: [],
            liveTools: [],
            expandedPapers: [],
            expandedCitations: [],
            citationsByPaper: {},
            fetchedCitations: [],
            fetchingCitations: [],
            showCitationIds: false,
            isThinking: false,
            activeTab: "papers",
          }),
      };
    },
    {
      name: "rezno-session",
      version: 3,
      // v2: the agent searches several sources, so the old retrieval defaults (10 / 5) are too small.
      migrate: (persisted) => {
        const old = persisted as { settings?: Settings };
        return {
          ...old,
          settings: {
            ...old.settings,
            per_query: 40,
            top_k: 20,
            sources: ["arxiv", "semantic_scholar", "openalex"],
          },
        } as never;
      },
      partialize: (s) => ({
        messages: s.messages,
        runs: s.runs,
        selectedRunId: s.selectedRunId,
        settings: s.settings,
        dark: s.dark,
        threadId: s.threadId,
      }),
      onRehydrateStorage: () => (s) => {
        if (s) {
          document.documentElement.classList.toggle("dark", s.dark);
          document.getElementById("theme-color")?.setAttribute("content", s.dark ? "#000000" : "#ffffff");
        }
      },
    },
  ),
);


/** Run one agent turn. The user's message must already be in `messages` (unless resuming). */
async function runTurn(question: string, opts: { resume?: "allow" | "always" | "deny" } = {}): Promise<void> {
  const { settings, threadId } = useApp.getState();
  const startedAt = Date.now();
  controller = new AbortController();
  useApp.setState({
    isThinking: true,
    thinkingOpen: true,
    thinkingLabel: "Thinking…",
    progressLog: [],
    liveTools: [],
    thinkingSince: startedAt,
  });

  try {
    const result: TurnResult = await streamAgent(
      {
        thread_id: threadId,
        ...(opts.resume ? { resume: opts.resume } : { question }),
        settings: {
          per_query: settings.per_query,
          top_k: settings.top_k,
          response_length: settings.response_length,
          allow_web: settings.allow_web,
          sources: settings.sources,
        },
      },
      {
        signal: controller.signal,
        onProgress: (line) =>
          useApp.setState((st) => ({ progressLog: [...st.progressLog, line], thinkingLabel: line })),
        onTool: (event) =>
          useApp.setState((st) => {
            const defined = Object.fromEntries(Object.entries(event).filter(([, v]) => v !== undefined));
            const known = st.liveTools.some((t) => t.id === event.id);
            return {
              liveTools: known
                ? st.liveTools.map((t) => (t.id === event.id ? { ...t, ...defined } : t))
                : [...st.liveTools, { label: "Working", status: "running", ...defined } as ToolCall],
            };
          }),
        onArtifact: (run) =>
          useApp.setState((st) => {
            const exists = st.runs.some((r) => r.id === run.id);
            const runs = exists
              ? st.runs.map((r) =>
                  r.id === run.id
                    ? { ...run, papers: run.papers.map((p) => ({ ...p, status: r.papers.find((o) => o.arxiv_id === p.arxiv_id)?.status ?? p.status, note: r.papers.find((o) => o.arxiv_id === p.arxiv_id)?.note ?? p.note })) }
                    : r,
                )
              : [...st.runs, run].slice(-MAX_RUNS);
            return {
              runs,
              selectedRunId: run.id,
              ...(exists ? {} : { expandedPapers: [], expandedCitations: [], showCitationIds: false }),
            };
          }),
      },
    );
    useApp.setState((st) => {
      const pool = st.runs.flatMap((r) => r.papers);
      const message: Message = {
        id: uid(),
        role: "assistant",
        content: result.content,
        intent: result.intent,
        is_unsourced: result.is_unsourced,
        is_fallback: result.is_fallback,
        claims: result.claims,
        sources: sourcesFor(result.content, result.claims, pool),
        approval: result.approval ? { ...result.approval, status: "pending" } : undefined,
        tools: st.liveTools.map((t) => (t.status === "running" ? { ...t, status: "done" } : t)),
      };
      return {
        isThinking: false,
        thinkingOpen: false,
        thinkingLabel: "Answer ready",
        liveTools: [],
        messages: [...st.messages, message],
      };
    });
  } catch (e) {
    const aborted = e instanceof DOMException && e.name === "AbortError";
    const detail = e instanceof Error ? e.message : String(e);
    useApp.setState((st) => ({
      isThinking: false,
      thinkingOpen: false,
      liveTools: [],
      messages: aborted
        ? st.messages
        : [
            ...st.messages,
            {
              id: uid(),
              role: "assistant",
              content: `The research run failed before an answer could be produced. ${detail}`,
              is_error: true,
              claims: [],
            },
          ],
    }));
    if (aborted) useApp.getState().notify("Stopped the research run.");
  } finally {
    controller = null;
  }
}

/** Derived: the run the workspace is currently showing. */
export const selectCurrentRun = (s: AppState): Run | undefined =>
  s.runs.find((r) => r.id === s.selectedRunId) ?? s.runs[s.runs.length - 1];

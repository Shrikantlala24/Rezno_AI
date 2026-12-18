export type Role = "user" | "assistant";
export type ScreenStatus = "unreviewed" | "keep" | "maybe" | "skip";
export type Intent = "new_search" | "follow_up_grounded" | "follow_up_general" | "agent";
export type ResponseLength = "brief" | "standard" | "detailed";
export type SearchStatus = "success" | "partial_results" | "no_results" | "search_error";
export type SourceKey = "arxiv" | "semantic_scholar" | "openalex";
export type TabKey = "papers" | "graph" | "compare";

export interface Claim {
  claim: string;
  arxiv_id: string;
  supporting_sentence: string;
}

export interface Source {
  id: string;
  title: string;
  url: string;
}

/** A tool call the agent wants to make and is waiting for consent on. */
export interface Approval {
  tool: string;
  provider: string;
  query: string;
  status: "pending" | "approved" | "denied";
}

/** What the agent did to produce an answer, kept so the trace can be reopened. */
export interface Trace {
  steps: string[];
  seconds: number;
}

/** One step the agent took (a tool call), shown as a card in the chat. */
export interface ToolCall {
  id: string;
  name?: string;
  label: string;
  detail?: string;
  query?: string;
  status: "running" | "done" | "error";
  count?: number;
  /** The paper table (run) this step created or changed. */
  artifact_id?: string;
  view?: "graph";
  sources?: Record<string, number>;
  /** Plain-text detail of what the step did, shown when the card is opened. */
  output?: string;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  intent?: Intent;
  is_unsourced?: boolean;
  is_fallback?: boolean;
  is_error?: boolean;
  claims: Claim[];
  sources?: Source[];
  approval?: Approval;
  trace?: Trace;
  tools?: ToolCall[];
}

export interface Paper {
  arxiv_id: string;
  title: string;
  authors: string[];
  author_line: string;
  summary: string;
  published: string;
  pdf_url: string;
  abs_url: string;
  primary_category: string;
  relevance_score: number;
  status: ScreenStatus;
  note: string;
  year?: number | null;
  venue?: string;
  citation_count?: number | null;
  tldr?: string;
  doi?: string;
  sources?: string[];
}

export interface GraphNode {
  id: string;
  label: string;
  type: "paper" | "concept";
  pdf_url: string;
  abs_url: string;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: "MENTIONS" | "SIMILAR_TO";
}

export interface Run {
  id: string;
  query: string;
  timestamp: string;
  search_status: SearchStatus;
  search_error: string;
  papers: Paper[];
  nodes: GraphNode[];
  edges: GraphEdge[];
  concepts: string[];
  citation_ids: string[];
  /** Results each source returned before merging, e.g. { arXiv: 38 }. */
  source_counts?: Record<string, number>;
}

export interface CitationEntry {
  kind: "reference" | "citing";
  title: string;
  year: string;
  authors: string;
  arxiv_id: string;
}

export interface Settings {
  per_query: number;
  top_k: number;
  num_queries: number;
  response_length: ResponseLength;
  /** Remember consent for live web search so the agent stops asking. */
  allow_web: boolean;
  /** Databases a search may use. */
  sources: SourceKey[];
}

export interface TurnResult {
  intent?: Intent;
  content: string;
  claims: Claim[];
  is_unsourced: boolean;
  is_fallback: boolean;
  approval?: Omit<Approval, "status"> | null;
  thread_id?: string;
}

import { FileText, Sparkles, TriangleAlert, User } from "lucide-react";
import { Children, Fragment, isValidElement, useEffect, useState, type ReactNode } from "react";
import Markdown from "react-markdown";
import { AgentActivity } from "@/components/agents/agent-activity";
import { Citation, type CitationItem } from "@/components/agents/citations";
import {
  Message as Row,
  MessageAvatar,
  MessageContent,
  MessageGroup,
} from "@/components/agents/message";
import { MessageBubble, MessageBubbleContent } from "@/components/agents/message-bubble";
import { StreamingResponse } from "@/components/agents/streaming-response";
import { TodoList, type TodoItem } from "@/components/agents/todo-list";
import { ToolApproval } from "@/components/agents/tool-approval";
import { ThinkingShimmer } from "@/components/agents/loading-states";
import { CITATION_MARKER as MARKER, STAGES, useApp } from "../store";
import type { Claim, Message } from "../types";

/** Turn "[2405.17357v3]" markers in rendered text into numbered beUI citation chips. */
function withCitations(children: ReactNode, sources: CitationItem[], prefix: string): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child !== "string") {
      return isValidElement<{ children?: ReactNode }>(child) && child.props.children
        ? { ...child, props: { ...child.props, children: withCitations(child.props.children, sources, prefix) } }
        : child;
    }
    const out: ReactNode[] = [];
    let last = 0;
    for (const m of child.matchAll(MARKER)) {
      const ids = m[1].split(/\s*[,;]\s*/);
      if (!ids.some((id) => sources.some((s) => s.id === id))) continue;
      const end = m.index + m[0].length;
      // Keep the last word before the marker and any punctuation after it in one
      // unbreakable group, so a chip never wraps away from the sentence it supports.
      const before = child.slice(last, m.index);
      const word = before.match(/(\S+)\s*$/);
      const punct = child.slice(end).match(/^[.,;:!?)]+/)?.[0] ?? "";
      out.push(word ? before.slice(0, word.index) : before);
      out.push(
        <span key={`${m.index}-group`} className="whitespace-nowrap">
          {word?.[1]}
          <span className="ml-1">
            {ids.map((id, i) => {
              const index = sources.findIndex((s) => s.id === id) + 1;
              return (
                <Fragment key={id}>
                  {index ? (
                    <Citation citationId={id} index={index} idPrefix={prefix} />
                  ) : (
                    <span className="text-[var(--muted-foreground)]">{id}</span>
                  )}
                  {i < ids.length - 1 ? " " : null}
                </Fragment>
              );
            })}
          </span>
          {punct && <span className="-ml-0.5">{punct}</span>}
        </span>,
      );
      last = end + punct.length;
    }
    if (!out.length) return child;
    out.push(child.slice(last));
    return <Fragment>{out}</Fragment>;
  });
}

function Answer({ content, sources, prefix }: { content: string; sources: CitationItem[]; prefix: string }) {
  const cite = (children: ReactNode) => withCitations(children, sources, prefix);
  return (
    <div className="ra-md">
      <Markdown
        components={{
          p: ({ children }) => <p>{cite(children)}</p>,
          li: ({ children }) => <li>{cite(children)}</li>,
        }}
      >
        {content}
      </Markdown>
    </div>
  );
}

/** Supporting claims for one paper, shown under its row in the sources list. */
function ClaimsFor({ claims }: { claims: Claim[] }) {
  return (
    <ul className="grid gap-2 border-l border-[var(--border)] pl-2.5">
      {claims.map((c, i) => (
        <li key={i} className="text-xs leading-relaxed">
          <p className="text-[var(--foreground)]">{c.claim}</p>
          <p className="mt-0.5 italic text-[var(--muted-foreground)]">“{c.supporting_sentence}”</p>
        </li>
      ))}
    </ul>
  );
}

function useElapsed(since: number, active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return Math.max(0, Math.round((now - since) / 1000));
}

/** The finished agent trace, collapsed above the answer it produced. */
function Trace({ message }: { message: Message }) {
  if (!message.trace) return null;
  const { steps, seconds } = message.trace;
  return (
    <AgentActivity
      className="mb-3"
      contentType="step"
      status="complete"
      duration={seconds}
      defaultOpen={false}
      summary={`Researched in ${seconds}s`}
      items={steps.map((label, i) => ({ id: `${message.id}-${i}`, type: "step", label, status: "complete" }))}
    />
  );
}

function AssistantBody({ message }: { message: Message }) {
  const retry = useApp((s) => s.retry);
  const resolve = useApp((s) => s.resolveApproval);

  if (message.is_error) {
    return (
      <MessageBubble variant="danger">
        <MessageBubbleContent>
          <span className="flex gap-2">
            <TriangleAlert className="mt-[2px] size-4 shrink-0" />
            <span>
              <strong className="block font-semibold">Research run failed</strong>
              {message.content}
            </span>
          </span>
        </MessageBubbleContent>
      </MessageBubble>
    );
  }

  if (message.approval) {
    const a = message.approval;
    return (
      <ToolApproval
        tool={a.tool}
        title="Search the live web?"
        description="This question goes beyond the loaded papers. The agent can answer it from a web search, but the answer will not be grounded in retrieved papers."
        parameters={[
          { id: "query", label: "Query", value: a.query },
          { id: "provider", label: "Provider", value: a.provider },
        ]}
        status={a.status === "pending" ? "pending" : a.status}
        defaultOpen
        onApprove={() => void resolve(message.id, "once")}
        onAlwaysAllow={() => void resolve(message.id, "always")}
        onDeny={() => void resolve(message.id, "deny")}
      />
    );
  }

  const sources: CitationItem[] = (message.sources ?? []).map((s) => ({
    id: s.id,
    title: s.title,
    domain: `arxiv.org · ${s.id}`,
    url: s.url,
    icon: <FileText className="size-3.5" />,
    detail: (() => {
      const mine = message.claims.filter((c) => c.arxiv_id === s.id);
      return mine.length ? <ClaimsFor claims={mine} /> : undefined;
    })(),
  }));
  const prefix = `src-${message.id}`;

  return (
    <>
      <Trace message={message} />
      <StreamingResponse
        status="complete"
        copyText={message.content}
        onRetry={() => void retry(message.id)}
        sources={sources}
        sourceIdPrefix={prefix}
      >
        <Answer content={message.content} sources={sources} prefix={prefix} />
      </StreamingResponse>
      {message.is_unsourced ? (
        <p className="mt-3 text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
          {message.is_fallback
            ? "LIVE WEB SEARCH · ROUTER FALLBACK · NOT FROM RETRIEVED PAPERS"
            : "LIVE WEB SEARCH · NOT FROM RETRIEVED PAPERS"}
        </p>
      ) : null}
    </>
  );
}

const avatar = (user: boolean) =>
  user ? "bg-[var(--mark-coral)] text-white" : "bg-[#F3C778] text-[#5A3B00]";

function MessageRow({ message }: { message: Message }) {
  const user = message.role === "user";
  return (
    <Row from={message.role} animateIn>
      <MessageAvatar className={avatar(user)}>
        {user ? <User className="size-[13px]" /> : <Sparkles className="size-[13px]" />}
      </MessageAvatar>
      <MessageContent>
        {user ? (
          <MessageBubble variant="solid">
            <MessageBubbleContent>{message.content}</MessageBubbleContent>
          </MessageBubble>
        ) : (
          <AssistantBody message={message} />
        )}
      </MessageContent>
    </Row>
  );
}

/** Live agent surface: one line for what the agent is doing, and the plan when it is running a search. */
function Thinking() {
  const label = useApp((s) => s.thinkingLabel);
  const stage = useApp((s) => s.stage);
  const since = useApp((s) => s.thinkingSince);
  const seconds = useElapsed(since, true);

  const plan: TodoItem[] = STAGES.map((title, i) => ({
    id: title,
    title,
    status: i < stage ? "completed" : i === stage ? "in-progress" : "pending",
  }));

  return (
    <Row from="assistant" animateIn>
      <MessageAvatar className={avatar(false)}>
        <Sparkles className="size-[13px]" />
      </MessageAvatar>
      <MessageContent>
        <div className="flex w-full flex-col gap-3" role="status" aria-live="polite">
          <p className="flex items-baseline gap-2 text-sm">
            <ThinkingShimmer>{label}</ThinkingShimmer>
            <span className="text-xs tabular-nums text-[var(--muted-foreground)]">{seconds}s</span>
          </p>
          {stage >= 0 && <TodoList title="Research plan" items={plan} defaultOpen />}
        </div>
      </MessageContent>
    </Row>
  );
}

export function MessageList() {
  const messages = useApp((s) => s.messages);
  const isThinking = useApp((s) => s.isThinking);
  return (
    <MessageGroup spacing="default" className="pb-2 pt-1">
      {messages.map((m) => (
        <MessageRow key={m.id} message={m} />
      ))}
      {isThinking && <Thinking />}
    </MessageGroup>
  );
}


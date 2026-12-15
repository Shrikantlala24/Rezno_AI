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
import { Collapsible, CollapsibleContent, CollapsibleIndicator, CollapsibleTrigger } from "@/components/motion/collapsible";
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
      const known = ids.filter((id) => sources.some((s) => s.id === id));
      if (!known.length) continue;
      out.push(child.slice(last, m.index));
      // Known papers become chips; ids outside the ranked set stay as muted plain text.
      ids.forEach((id, i) => {
        const index = sources.findIndex((s) => s.id === id) + 1;
        out.push(
          index ? (
            <Citation key={`${m.index}-${id}`} citationId={id} index={index} idPrefix={prefix} />
          ) : (
            <span key={`${m.index}-${id}`} className="text-[var(--muted-foreground)]">
              {id}
            </span>
          ),
          i < ids.length - 1 ? " " : null,
        );
      });
      last = m.index + m[0].length;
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

function ClaimRow({ claim }: { claim: Claim }) {
  return (
    <div className="border-t border-[var(--border)] px-3 py-[10px] first:border-t-0">
      <p className="text-sm font-semibold leading-snug text-[var(--foreground)]">{claim.claim}</p>
      <p className="mt-1 text-xs leading-relaxed text-[var(--muted-foreground)]">
        <span className="text-[var(--foreground)]">{claim.arxiv_id}</span>
        <span> · </span>
        <span className="italic">“{claim.supporting_sentence}”</span>
      </p>
    </div>
  );
}

function Evidence({ message }: { message: Message }) {
  const open = useApp((s) => s.expandedEvidence.includes(message.id));
  const toggle = useApp((s) => s.toggleEvidence);
  const n = message.claims.length;
  return (
    <Collapsible
      open={open}
      onOpenChange={() => toggle(message.id)}
      className="mt-3 overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)]"
    >
      <CollapsibleTrigger className="flex w-full items-center gap-2 px-3 py-[9px] text-xs uppercase tracking-[0.07em] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)]">
        <CollapsibleIndicator className="grid size-3 place-items-center" />
        <span>
          Evidence · {n} supporting {n === 1 ? "claim" : "claims"}
        </span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="border-t border-[var(--border)]">
          {message.claims.map((c, i) => (
            <ClaimRow key={i} claim={c} />
          ))}
        </div>
      </CollapsibleContent>
    </Collapsible>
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
      ) : (
        message.claims.length > 0 && <Evidence message={message} />
      )}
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

/** Live agent surface: what it is doing now, plus the fixed research plan. */
function Thinking() {
  const label = useApp((s) => s.thinkingLabel);
  const log = useApp((s) => s.progressLog);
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
        <div className="flex w-full flex-col gap-2">
          <AgentActivity
            contentType="step"
            status="working"
            duration={seconds}
            defaultOpen
            activeLabel={<ThinkingShimmer>{label}</ThinkingShimmer>}
            items={log.map((line, i) => ({
              id: `${i}-${line}`,
              type: "step",
              label: line,
              status: i === log.length - 1 ? "active" : "complete",
            }))}
          />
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


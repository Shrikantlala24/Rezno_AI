import { ArrowRight, Search } from "lucide-react";
import { PromptInput } from "@/components/agents/prompt-input";
import { MessageScroller } from "@/components/agents/message-scroller";
import { useApp } from "../store";
import { emptyIcon } from "../lib/ui";
import type { ResponseLength } from "../types";
import { MessageList } from "./MessageList";

const STEPS = ["retrieve", "rank", "synthesize", "map"];

function RailHead() {
  return (
    <div className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
      <h2 className="text-sm font-medium tracking-[-0.01em] text-[var(--foreground)]">
        Conversation
      </h2>
      <span className="whitespace-nowrap text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)]">
        grounded synthesis
      </span>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="flex min-h-[38vh] items-center justify-center px-4 py-6 text-center">
      <div className="ra-fade-up max-w-[440px]">
        <div className={emptyIcon}>
          <Search className="h-[18px] w-[18px] text-[var(--foreground)]" />
        </div>
        <h2 className="mb-3 text-2xl leading-tight tracking-[-0.05em] text-[var(--foreground)]">
          What are you researching?
        </h2>
        <p className="mx-auto mb-5 max-w-[420px] text-sm leading-relaxed text-[var(--muted-foreground)]">
          Ask a question. The agent generates search variants, retrieves and ranks papers,
          synthesizes the evidence, and maps the concepts around the result set.
        </p>
        <ol className="flex flex-wrap items-center justify-center gap-x-1 gap-y-2" aria-label="Research steps">
          {STEPS.map((step, i) => (
            <li key={step} className="flex items-center gap-1">
              <span className="rounded-full border border-[var(--border)] bg-[var(--card)] px-[10px] py-[6px] text-xs uppercase tracking-[0.08em] text-[var(--foreground)]">
                {step}
              </span>
              {i < STEPS.length - 1 && (
                <ArrowRight aria-hidden className="h-3 w-3 text-[var(--muted-foreground)]" />
              )}
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

const LENGTHS = [
  { value: "brief", label: "Brief" },
  { value: "standard", label: "Standard" },
  { value: "detailed", label: "Detailed" },
];

function Composer() {
  const isThinking = useApp((s) => s.isThinking);
  const length = useApp((s) => s.settings.response_length);
  const setLength = useApp((s) => s.setResponseLength);
  const submit = useApp((s) => s.submit);
  const stop = useApp((s) => s.stop);

  return (
    <div className="shrink-0 pt-4 max-[899px]:sticky max-[899px]:bottom-0 max-[899px]:bg-[var(--background)] max-[899px]:pb-2">
      <p className="mb-2 text-xs uppercase tracking-[0.1em] text-[var(--muted-foreground)]">
        Ask a research question
      </p>
      <PromptInput
        models={LENGTHS}
        model={length}
        onModelChange={(v) => setLength(v as ResponseLength)}
        onSubmit={(value) => void submit(value)}
        loading={isThinking}
        onStop={stop}
        minRows={2}
        maxRows={8}
        labels={{
          placeholder: "Ask a research question…",
          label: "Research question",
          chooseModel: "Answer length",
          send: "Send question",
          stop: "Stop the research run",
        }}
      />
    </div>
  );
}

export function ConversationRail() {
  const hasMessages = useApp((s) => s.messages.length > 0);
  const isThinking = useApp((s) => s.isThinking);

  return (
    <section className="flex w-full min-w-0 flex-col min-[900px]:h-full min-[900px]:min-h-0 min-[900px]:w-[30%]">
      <RailHead />
      {hasMessages || isThinking ? (
        <MessageScroller
          busy={isThinking}
          label="Research conversation"
          className="min-h-0 flex-1 max-[899px]:h-[60vh] max-[899px]:flex-none"
          viewportClassName="ra-scroll -mr-3 pr-3"
        >
          <MessageList />
        </MessageScroller>
      ) : (
        <div className="ra-scroll -mr-3 min-h-0 flex-1 overflow-y-auto pr-3 max-[899px]:max-h-[60vh]">
          <EmptyState />
        </div>
      )}
      <Composer />
    </section>
  );
}

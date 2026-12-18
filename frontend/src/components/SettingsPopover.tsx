import { ChevronRight, Settings, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApprovalCard } from "@/components/agents/approval-card";
import { CopyButton } from "@/components/motion/copy-button";
import {
  MultiSelect,
  MultiSelectContent,
  MultiSelectEmpty,
  MultiSelectInput,
  MultiSelectItem,
  MultiSelectList,
  MultiSelectTrigger,
  MultiSelectValue,
} from "@/components/motion/multi-select";
import { RangeSlider } from "@/components/motion/range-slider";
import { Switch } from "@/components/motion/switch";
import { Tabs, TabsList, TabsTrigger } from "@/components/motion/tabs";
import { Tooltip } from "@/components/motion/tooltip";
import { selectCurrentRun, useApp } from "../store";
import { cn, focusRing, iconBtn } from "../lib/ui";
import type { ResponseLength, SourceKey } from "../types";

// Stable reference: a fresh [] per store read would re-render forever when there is no run.
const NO_IDS: string[] = [];

const sectionLabel =
  "mb-[10px] mt-4 text-xs uppercase tracking-[0.11em] text-[var(--muted-foreground)]";
const helpText = "mt-[6px] text-xs leading-relaxed text-[var(--muted-foreground)]";

function Slider({
  label, field, min, max, step, hint,
}: {
  label: string;
  field: "per_query" | "top_k" | "num_queries";
  min: number;
  max: number;
  step: number;
  hint: string;
}) {
  const value = useApp((s) => s.settings[field]);
  const setSetting = useApp((s) => s.setSetting);
  return (
    <div className="mb-4">
      <div className="mb-2 flex items-center justify-between gap-3">
        <label className="text-sm text-[var(--foreground)]">{label}</label>
        <span className="text-sm text-[var(--muted-foreground)]">{value}</span>
      </div>
      <RangeSlider
        aria-label={label}
        min={min}
        max={max}
        step={step}
        value={value}
        onValueChange={(v) => setSetting(field, v)}
        showTicks={(max - min) / step <= 12}
      />
      <p className={helpText}>{hint}</p>
    </div>
  );
}

const LENGTHS: { value: ResponseLength; label: string; hint: string }[] = [
  { value: "brief", label: "Brief", hint: "1–2 sentences · tight evidence." },
  { value: "standard", label: "Standard", hint: "3–5 sentences · balanced evidence." },
  { value: "detailed", label: "Detailed", hint: "5–8 sentences · expanded evidence." },
];

const SOURCES: { value: SourceKey; label: string }[] = [
  { value: "arxiv", label: "arXiv" },
  { value: "semantic_scholar", label: "Semantic Scholar" },
  { value: "openalex", label: "OpenAlex" },
];

function SourcesSection() {
  const sources = useApp((s) => s.settings.sources);
  const setSetting = useApp((s) => s.setSetting);
  return (
    <div>
      <p className={sectionLabel}>Sources</p>
      <MultiSelect
        value={sources}
        // At least one database always stays on, so a search can never be empty by choice.
        onValueChange={(v) => v.length > 0 && setSetting("sources", v as SourceKey[])}
      >
        <MultiSelectTrigger>
          <MultiSelectValue placeholder="Choose sources" />
          <MultiSelectInput aria-label="Search sources" />
        </MultiSelectTrigger>
        <MultiSelectContent>
          <MultiSelectList ariaLabel="Sources">
            {SOURCES.map((o) => (
              <MultiSelectItem key={o.value} value={o.value} textValue={o.label}>
                {o.label}
              </MultiSelectItem>
            ))}
            <MultiSelectEmpty>No source found.</MultiSelectEmpty>
          </MultiSelectList>
        </MultiSelectContent>
      </MultiSelect>
      <p className={helpText}>Databases a search may use. At least one stays on.</p>
    </div>
  );
}

function ResponseSection() {
  const length = useApp((s) => s.settings.response_length);
  const set = useApp((s) => s.setResponseLength);
  return (
    <div>
      <p className={sectionLabel}>Response</p>
      <Tabs<ResponseLength> value={length} onValueChange={set} variant="segment">
        <TabsList className="w-full">
          {LENGTHS.map((l) => (
            <TabsTrigger key={l.value} value={l.value} className="flex-1">
              {l.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <p className={helpText}>{LENGTHS.find((l) => l.value === length)?.hint}</p>
    </div>
  );
}

function AgentSection() {
  const allowWeb = useApp((s) => s.settings.allow_web);
  const setSetting = useApp((s) => s.setSetting);
  return (
    <div>
      <p className={sectionLabel}>Agent permissions</p>
      <div className="flex items-center justify-between gap-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] px-3 py-[10px]">
        <span className="text-sm text-[var(--foreground)]">Always allow live web search</span>
        <Switch
          checked={allowWeb}
          onCheckedChange={(v) => setSetting("allow_web", v)}
          ariaLabel="Always allow live web search"
        />
      </div>
      <p className={helpText}>
        Off: the agent asks before leaving the retrieved papers for a web search.
      </p>
    </div>
  );
}

function StatTile({ label, value }: { label: string; value: number }) {
  return (
    <div className="w-full rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)] px-3 py-[10px]">
      <p className="text-xs uppercase tracking-[0.1em] text-[var(--muted-foreground)]">{label}</p>
      <p className="mt-1 text-xl text-[var(--foreground)]">{value}</p>
    </div>
  );
}

function SessionSection() {
  const messageCount = useApp((s) => s.messages.length);
  const runCount = useApp((s) => s.runs.length);
  const citationIds = useApp((s) => selectCurrentRun(s)?.citation_ids ?? NO_IDS);
  const showIds = useApp((s) => s.showCitationIds);
  const toggleIds = useApp((s) => s.toggleCitationIds);
  const clearSession = useApp((s) => s.clearSession);
  const [confirming, setConfirming] = useState(false);
  return (
    <div>
      <p className={sectionLabel}>Session</p>
      <div className="grid grid-cols-2 gap-2">
        <StatTile label="Messages" value={messageCount} />
        <StatTile label="Runs" value={runCount} />
      </div>
      {citationIds.length > 0 && (
        <div className="mt-3 overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)]">
          <div className="flex items-center">
            <button
              onClick={toggleIds}
              className={`flex min-w-0 flex-1 items-center gap-2 px-3 py-[9px] text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)] transition-colors duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`}
            >
              <ChevronRight
                className={cn("h-3 w-3 transition-transform duration-150", showIds && "rotate-90")}
              />
              <span>Citation IDs · {citationIds.length}</span>
            </button>
            <CopyButton
              className="mr-2 shrink-0"
              value={() => citationIds.join("\n")}
              aria-label="Copy citation IDs"
            />
          </div>
          {showIds && (
            <div className="ra-scroll max-h-[140px] overflow-y-auto border-t border-[var(--border)] px-3 py-2">
              {citationIds.map((id) => (
                <p key={id} className="text-xs leading-relaxed text-[var(--foreground)]">
                  {id}
                </p>
              ))}
            </div>
          )}
        </div>
      )}
      {confirming ? (
        <ApprovalCard
          className="mt-3"
          title="Clear this session?"
          description={`This removes ${messageCount} messages and ${runCount} search runs from this browser. It cannot be undone.`}
          approveLabel="Clear session"
          labels={{ reject: "Keep it" }}
          onApprove={() => {
            clearSession();
            setConfirming(false);
          }}
          onReject={() => setConfirming(false)}
        />
      ) : (
        <button
          onClick={() => setConfirming(true)}
          className={`mt-3 flex h-9 w-full items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] text-sm text-[var(--foreground)] transition-colors duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`}
        >
          <Trash2 className="h-[14px] w-[14px]" />
          <span>Clear session</span>
        </button>
      )}
    </div>
  );
}

export function SettingsPopover() {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  // Height left between the trigger and the bottom of the window, kept current while open.
  const [room, setRoom] = useState(600);

  useEffect(() => {
    if (!open) return;
    const measure = () => {
      const r = trigger.current?.getBoundingClientRect();
      if (r) setRoom(Math.max(240, window.innerHeight - r.bottom - 8 - 16));
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    // Move focus into the dialog so keyboard users land on its first control.
    root.current?.querySelector<HTMLElement>('[role="dialog"] [role="slider"], [role="dialog"] button')?.focus();
    const onDown = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative">
      <Tooltip content="Research settings" side="bottom">
        <button
          ref={trigger}
          onClick={() => setOpen((o) => !o)}
          aria-label="Research settings"
          aria-expanded={open}
          aria-haspopup="dialog"
          className={iconBtn}
        >
          <Settings className="h-4 w-4" />
        </button>
      </Tooltip>
      {open && (
        <div
          role="dialog"
          aria-label="Research settings"
          className="absolute right-0 top-full z-40 mt-2 w-[390px] max-w-[calc(100vw-32px)] rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--popover)] p-4 text-[var(--popover-foreground)] shadow-[var(--shadow-float)]"
        >
          <div className="ra-scroll w-full overflow-y-auto overscroll-contain" style={{ maxHeight: Math.min(room - 32, 760) }}>
            <p className="text-sm font-medium tracking-[-0.01em] text-[var(--foreground)]">
              Settings
            </p>
            <p className="mt-1 text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]">
              search · response · session
            </p>
            <SourcesSection />
            <p className={sectionLabel}>Search controls</p>
            <Slider label="Papers per source" field="per_query" min={10} max={100} step={10}
              hint="How many results to ask each database for (arXiv, Semantic Scholar, OpenAlex)." />
            <Slider label="Papers per table" field="top_k" min={10} max={50} step={5}
              hint="How many of the merged, ranked papers go into each paper table." />
            <ResponseSection />
            <AgentSection />
            <SessionSection />
          </div>
        </div>
      )}
    </div>
  );
}


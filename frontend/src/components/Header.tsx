import { FlaskConical, Moon, Sun } from "lucide-react";
import { ContextMeter } from "@/components/agents/context-meter";
import { Tooltip } from "@/components/motion/tooltip";
import { MAX_RUNS_STORED, useApp } from "../store";
import { iconBtn } from "../lib/ui";

/** Session usage: the research runs kept in this session, out of the most it will hold. */
function UsageMeter() {
  const runs = useApp((s) => s.runs.length);
  const messages = useApp((s) => s.messages.length);
  const freeUp = useApp((s) => s.freeUpRuns);
  return (
    <ContextMeter
      segments={[{ key: "runs", label: "Search runs", tokens: runs }]}
      limit={MAX_RUNS_STORED}
      warnAt={0.7}
      dangerAt={0.9}
      onCompact={runs > 3 ? () => freeUp(3) : undefined}
      formatTokens={(n) => String(Math.round(n))}
      align="end"
      side="bottom"
      labels={{
        trigger: `Session usage: ${runs} of {limit} runs stored · ${messages} messages`,
        collapse: "Hide session usage",
        tokens: "/ {limit} runs",
        free: "Room left",
        warning: "Nearing the limit. Free up older runs to make room.",
        danger: "Almost full. The oldest run is dropped on the next search.",
        compact: "Free up",
        compacting: "Freeing up",
        warningReached: "Session {percent}% full",
      }}
    />
  );
}

export function Header() {
  const dark = useApp((s) => s.dark);
  const toggleTheme = useApp((s) => s.toggleTheme);

  return (
    <header className="flex shrink-0 items-end justify-between gap-4 border-b border-[var(--border)] pb-4 pt-1">
      <div className="flex min-w-0 items-center gap-3">
        <div className="grid h-[30px] w-[30px] place-items-center rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)]">
          <FlaskConical className="h-4 w-4 text-[var(--mark-coral)]" />
        </div>
        <div>
          <h1 className="text-xl font-medium leading-none tracking-[-0.05em] text-[var(--foreground)]">
            Research Agent
          </h1>
          <p className="mt-2 text-xs uppercase tracking-[0.11em] text-[var(--muted-foreground)]">
            paper retrieval · ranking · synthesis · citation intelligence
          </p>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <div className="hidden items-center gap-2 text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)] min-[900px]:flex">
          <span className="h-[7px] w-[7px] rounded-full bg-[var(--graph-concept)]" />
          <span>session active</span>
        </div>
        <UsageMeter />
        <Tooltip content={dark ? "Light mode" : "Dark mode"} side="bottom">
          <button onClick={toggleTheme} aria-label="Toggle theme" className={iconBtn}>
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </Tooltip>
      </div>
    </header>
  );
}

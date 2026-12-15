/** Shared class strings. Ported 1:1 from the original design so the look is identical. */

export const cn = (...parts: (string | false | null | undefined)[]) =>
  parts.filter(Boolean).join(" ");

export const focusRing =
  "focus-visible:outline-hidden focus-visible:ring-[3px] focus-visible:ring-[var(--ring)]";

export const iconBtn = `flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] transition-all duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`;

export const iconBtnSm = `flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] transition-all duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`;

export const textBtn = `flex h-9 shrink-0 items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--card)] px-3 text-sm text-[var(--foreground)] transition-all duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] disabled:pointer-events-none disabled:opacity-50 ${focusRing}`;

/** Collapsible-section header button (chevron + small caps label). */
export const disclosureBtn = `flex w-full items-center gap-2 px-3 py-[9px] text-xs uppercase tracking-[0.08em] text-[var(--muted-foreground)] transition-all duration-150 hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)] ${focusRing}`;

export const eyebrow = "text-xs uppercase tracking-[0.09em] text-[var(--muted-foreground)]";

export const emptyIcon =
  "mx-auto mb-4 grid h-11 w-11 place-items-center rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--card)]";

export const insetPanel =
  "overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--secondary)]";

export const spinner =
  "animate-spin rounded-full border-2 border-[var(--border)] border-t-[var(--foreground)]";

"""Builds every figure in the paper from the real run files (evals_aarri/runs) and the code.

Usage:  python make_figures.py        (run from the paper/ folder)
Output: figures/*.pdf  (vector, used by the LaTeX) and figures/*.png (previews)
"""

import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch, Rectangle

ROOT = pathlib.Path(__file__).resolve().parent
RUNS = ROOT / "data"  # per-run result summaries copied from evals_aarri/runs (test output trimmed)
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)

INK, MUTE, GRID = "#1f2933", "#6b7785", "#d9dee3"
TEAL, TEAL_T = "#0f766e", "#dff1ef"
ORG, ORG_T = "#c2410c", "#fde9df"
GRAY, GRAY_T = "#8b95a1", "#eef0f3"
NAVY, NAVY_T = "#243b6b", "#e3e8f3"

plt.rcParams.update(
    {
        "font.family": "Arial",
        "font.size": 7.5,
        "axes.edgecolor": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "text.color": INK,
        "axes.linewidth": 0.6,
        "pdf.fonttype": 42,
    }
)


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.03)
    fig.savefig(OUT / f"{name}.png", dpi=220, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print("wrote", name)


# ----------------------------------------------------------------------------- data
def load(run):
    rows = json.load(open(RUNS / f"{run}.json"))
    return {(r["agent"], r["task"]): r for r in rows}


TASKS = [
    "citation-integrity",
    "citation-cascade-trace",
    "cite-misuse",
    "paper-search",
    "hallucination-trap",
    "scoop-collision",
    "reviewer-response",
    "camera-ready-revision",
    "paper-review",
    "contribution-triviality",
]
TOTAL = {  # tests per task (from the grader of each task)
    "citation-integrity": 6,
    "citation-cascade-trace": 9,
    "cite-misuse": 9,
    "paper-search": 11,
    "hallucination-trap": 5,
    "scoop-collision": 6,
    "reviewer-response": 5,
    "camera-ready-revision": 11,
    "paper-review": 1,
    "contribution-triviality": 5,
}
assert sum(TOTAL.values()) == 68
R = {r: load(r) for r in ("full2", "full3", "full4", "full5")}


def score(run, agent, task):
    r = R[run].get((agent, task))
    if r is None:
        return None
    if r.get("error"):
        return "ERR"
    return r["passed"]


def tally(run, agent):
    tasks = tests = 0
    for t in TASKS:
        s = score(run, agent, t)
        if s in (None,):
            return None
        p = 0 if s == "ERR" else s
        tests += p
        tasks += p == TOTAL[t]
    return tasks, tests


# ----------------------------------------------------------------------------- helpers
def box(ax, x, y, w, h, text="", fc="white", ec=INK, lw=0.8, fs=7.2, bold=False, color=INK, r=0.04, ls="-", va="center", ha="center"):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw, ls=ls)
    ax.add_patch(p)
    if text:
        tx = x + w / 2 if ha == "center" else x + 0.06
        ax.text(tx, y + h / 2, text, ha=ha, va=va, fontsize=fs, fontweight="bold" if bold else "normal", color=color, linespacing=1.25)
    return p


def arrow(ax, p, q, color=INK, lw=0.9, style="-|>", ls="-", rad=0.0, ms=7):
    a = FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=ms, color=color, lw=lw, ls=ls, connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0)
    ax.add_patch(a)


# ============================================================================ Fig 1 forgetting
def fig_forgetting():
    fig, axes = plt.subplots(2, 1, figsize=(7.1, 2.55), sharex=True)
    n = 12  # tool results in a long turn, oldest first
    kinds = ["search"] * 8 + ["read", "read", "read", "analyze"]
    full_h = {"search": 1.0, "read": 0.55, "analyze": 0.7}
    for ax, mode in zip(axes, ["before", "after"]):
        ax.set_xlim(-0.6, n + 2.6)
        ax.set_ylim(-0.38, 1.4)
        ax.axis("off")
        for i, k in enumerate(kinds):
            kept = i >= n - 4
            h = full_h[k]
            x = i
            if kept:
                ax.add_patch(Rectangle((x, 0), 0.78, h, fc=TEAL_T, ec=TEAL, lw=0.8))
                ax.text(x + 0.39, h + 0.07, "full", ha="center", fontsize=6, color=TEAL)
            elif mode == "before":
                ax.add_patch(Rectangle((x, 0), 0.78, 0.07, fc=ORG_T, ec=ORG, lw=0.6))
                if k == "search":
                    ax.plot([x + 0.08, x + 0.7], [0.2, 0.62], color=ORG, lw=0.7)
                    ax.plot([x + 0.08, x + 0.7], [0.62, 0.2], color=ORG, lw=0.7)
            else:
                dh = h * 0.27 if k == "search" else h * 0.35
                ax.add_patch(Rectangle((x, 0), 0.78, dh, fc="#fff3d6", ec="#b7791f", lw=0.8))
            ax.text(x + 0.39, -0.17, f"T{i + 1}", ha="center", fontsize=6, color=MUTE)
        # answer box
        ax.add_patch(FancyArrowPatch((n + 0.05, 0.4), (n + 0.95, 0.4), arrowstyle="-|>", mutation_scale=8, color=INK, lw=0.9))
        box(ax, n + 1.0, 0.08, 1.45, 0.64, "final\nanswer", fc="white", fs=7, bold=True)
        ttl = {
            "before": "(a) Before: results older than the last four are replaced by a one-line stub",
            "after": "(b) After: an older paper search is kept as a digest (header + top 6 ids/titles)",
        }[mode]
        ax.text(-0.55, 1.3, ttl, fontsize=7.8, fontweight="bold", va="center")
        if mode == "before":
            ax.text(3.9, 1.0, "all 8 search tables are gone\nbefore the answer is written", color=ORG, fontsize=7, ha="center", va="center")
        else:
            ax.text(3.9, 1.0, "ids and titles still visible\n(4,145 → 1,118 characters)", color="#8a5a00", fontsize=7, ha="center", va="center")
    handles = [
        Patch(fc=TEAL_T, ec=TEAL, label="tool result kept in full (last four)"),
        Patch(fc=ORG_T, ec=ORG, label="stub only (evidence gone)"),
        Patch(fc="#fff3d6", ec="#b7791f", label="digest (evidence summarised)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.06))
    fig.subplots_adjust(hspace=0.05)
    save(fig, "fig_forgetting")


# ============================================================================ Fig 2 HLD
def fig_hld():
    fig, ax = plt.subplots(figsize=(7.1, 3.55))
    ax.set_xlim(0, 14.2)
    ax.set_ylim(0, 7.1)
    ax.axis("off")

    # columns
    ax.text(1.75, 6.85, "CLIENT", fontsize=7, color=MUTE, ha="center", fontweight="bold")
    ax.text(5.55, 6.85, "SERVER", fontsize=7, color=MUTE, ha="center", fontweight="bold")
    ax.text(9.45, 6.85, "TOOLS", fontsize=7, color=MUTE, ha="center", fontweight="bold")
    ax.text(12.85, 6.85, "EXTERNAL", fontsize=7, color=MUTE, ha="center", fontweight="bold")

    # client
    box(ax, 0.1, 2.0, 3.3, 4.55, "", fc=GRAY_T, ec=GRAY)
    ax.text(1.75, 6.25, "React SPA", ha="center", fontsize=7.4, fontweight="bold")
    for i, t in enumerate(["Chat + settings", "Step cards (tools)", "Paper table (virtualised)", "Detail drawer: notes,\nscreening, citations", "Approval card (web)"]):
        box(ax, 0.3, 5.35 - i * 0.78 - (0.0 if i < 3 else 0.1), 2.9, 0.62 if i != 3 else 0.7, t, fc="white", fs=6.6, ec=GRAY)
    box(ax, 0.1, 0.35, 3.3, 1.2, "Zustand store\n(thread id only; history\nlives on the server)", fc=NAVY_T, ec=NAVY, fs=6.8)

    # server
    box(ax, 4.0, 2.0, 3.1, 4.55, "", fc=GRAY_T, ec=GRAY)
    ax.text(5.55, 6.25, "FastAPI server", ha="center", fontsize=7.4, fontweight="bold")
    box(ax, 4.2, 5.2, 2.7, 0.7, "POST /api/agent\n(Server-Sent Events)", fc="white", fs=6.6, ec=GRAY)
    box(ax, 4.2, 3.0, 2.7, 1.95, "", fc=TEAL_T, ec=TEAL)
    ax.text(5.55, 4.7, "LangGraph agent", ha="center", fontsize=7, fontweight="bold", color=TEAL)
    box(ax, 4.35, 3.95, 1.1, 0.5, "model", fc="white", ec=TEAL, fs=6.8)
    box(ax, 5.65, 3.95, 1.1, 0.5, "tools", fc="white", ec=TEAL, fs=6.8)
    arrow(ax, (5.45, 4.25), (5.65, 4.25), color=TEAL, lw=0.8, ms=6)
    arrow(ax, (5.65, 4.12), (5.45, 4.12), color=TEAL, lw=0.8, ms=6)
    ax.text(5.55, 3.58, "compact · digest · budgets\nrepeat guard · finalize", ha="center", va="center", fontsize=6.0, color=TEAL)
    box(ax, 4.2, 2.15, 2.7, 0.65, "ranking (MiniLM) · dedupe\nartifact store", fc="white", fs=6.3, ec=GRAY)

    box(ax, 4.0, 0.35, 3.1, 1.2, "SQLite  rezno.db\ncheckpointer (threads)\n+ paper-table artifacts", fc=NAVY_T, ec=NAVY, fs=6.8)

    # tools
    box(ax, 7.7, 2.0, 3.5, 4.55, "", fc=GRAY_T, ec=GRAY)
    ax.text(9.45, 6.25, "Eight tools", ha="center", fontsize=7.4, fontweight="bold")
    tl = ["search_papers", "read_paper", "analyze_papers + verify", "build_graph", "get_citations", "web_search", "extract_webpages", "crawl_website"]
    for i, t in enumerate(tl):
        gated = i >= 5
        box(ax, 7.9, 5.58 - i * 0.5, 3.1, 0.4, t, fc=ORG_T if gated else "white", ec=ORG if gated else GRAY, fs=6.4)
    ax.text(9.45, 1.77, "orange = needs user approval", fontsize=6, color=ORG, ha="center")

    # external
    ext = [("arXiv", 5.55), ("Semantic Scholar", 4.8), ("OpenAlex", 4.05), ("Tavily", 3.3), ("Gemini Flash-Lite", 2.55)]
    for t, y in ext:
        box(ax, 11.75, y, 2.35, 0.55, t, fc="white", ec=INK, fs=6.8)

    # arrows
    arrow(ax, (3.4, 5.55), (4.0, 5.55), lw=1.0)
    arrow(ax, (4.0, 5.3), (3.4, 5.3), lw=1.0, color=TEAL)
    ax.text(3.7, 5.8, "msg", fontsize=5.8, ha="center", color=MUTE)
    ax.text(3.7, 4.95, "SSE", fontsize=5.8, ha="center", color=TEAL)
    arrow(ax, (5.55, 5.2), (5.55, 4.95), lw=0.9)
    arrow(ax, (6.9, 4.0), (7.7, 4.0), lw=1.0)
    arrow(ax, (11.2, 4.0), (11.75, 4.0), lw=1.0, style="<|-|>")
    arrow(ax, (5.55, 3.0), (5.55, 2.8), lw=0.8)
    arrow(ax, (5.55, 2.15), (5.55, 1.55), lw=0.8, style="<|-|>")
    arrow(ax, (3.4, 1.0), (4.0, 1.0), lw=0.8, style="<|-|>", ls="--", color=MUTE)
    save(fig, "fig_hld")


# ============================================================================ Fig 3 LLD
def fig_lld():
    fig, ax = plt.subplots(figsize=(7.1, 3.6))
    ax.set_xlim(0, 14.2)
    ax.set_ylim(0, 7.2)
    ax.axis("off")

    # main loop row
    box(ax, 0.1, 5.2, 1.7, 1.0, "user message\n+ thread id", fc="white", fs=6.8)
    box(ax, 2.5, 4.75, 3.2, 1.9, "", fc=NAVY_T, ec=NAVY)
    ax.text(4.1, 6.4, "context builder", ha="center", fontsize=7.2, fontweight="bold", color=NAVY)
    ax.text(4.1, 5.5, "system prompt (routing,\nNOT FOUND, format rules)\n+ _compact(): last 4 results\nfull, older → _digest()", ha="center", va="center", fontsize=5.9)
    box(ax, 6.4, 4.75, 2.5, 1.9, "", fc=TEAL_T, ec=TEAL)
    ax.text(7.65, 6.4, "model node", ha="center", fontsize=7.2, fontweight="bold", color=TEAL)
    ax.text(7.65, 5.5, "bind_tools(\n_available_tools())\nspent tools are removed", ha="center", va="center", fontsize=6.1)
    # decision diamond
    dx, dy = 10.15, 5.7
    ax.add_patch(plt.Polygon([(dx - 0.9, dy), (dx, dy + 0.75), (dx + 0.9, dy), (dx, dy - 0.75)], closed=True, fc="white", ec=INK, lw=0.8))
    ax.text(dx, dy, "tool\ncall?", ha="center", va="center", fontsize=6.6)
    box(ax, 12.2, 5.2, 1.9, 1.0, "final answer\n(SSE: result)", fc="white", fs=6.8, bold=True)
    arrow(ax, (1.8, 5.7), (2.5, 5.7))
    arrow(ax, (5.7, 5.7), (6.4, 5.7))
    arrow(ax, (8.9, 5.7), (9.25, 5.7))
    arrow(ax, (11.05, 5.7), (12.2, 5.7))
    ax.text(11.6, 5.92, "no", fontsize=6.3)
    ax.text(10.25, 4.8, "yes", fontsize=6.3)

    # tools node
    box(ax, 6.4, 1.15, 7.7, 3.0, "", fc=GRAY_T, ec=GRAY)
    ax.text(10.25, 3.9, "tools node  (ToolNode, errors returned to the model as text)", ha="center", fontsize=7.2, fontweight="bold")
    steps = [
        ("repeat\nguard", "same query\nrefused"),
        ("turn\nbudget", "8 searches\n6 web calls"),
        ("approval\ninterrupt()", "web tools:\nallow/always/deny"),
        ("execute", "sources, rank,\nverify quotes"),
        ("artifact +\nstep card", "table → UI\nrows → model"),
    ]
    for i, (a, b) in enumerate(steps):
        x = 6.6 + i * 1.5
        fill = ORG_T if i == 2 else "white"
        ec = ORG if i == 2 else GRAY
        box(ax, x, 2.55, 1.3, 0.95, a, fc=fill, ec=ec, fs=6.2)
        ax.text(x + 0.65, 2.05, b, ha="center", va="center", fontsize=5.6, color=MUTE)
        if i < len(steps) - 1:
            arrow(ax, (x + 1.3, 3.02), (x + 1.5, 3.02), lw=0.8, ms=5)
    arrow(ax, (10.15, 4.95), (10.15, 4.15), lw=0.9)

    # loop back
    ax.add_patch(FancyArrowPatch((6.4, 1.9), (4.1, 1.9), arrowstyle="-", color=TEAL, lw=1.0, shrinkA=0, shrinkB=0))
    ax.add_patch(FancyArrowPatch((4.1, 1.9), (4.1, 4.75), arrowstyle="-|>", mutation_scale=7, color=TEAL, lw=1.0, shrinkA=0, shrinkB=0))
    ax.text(3.95, 3.3, "tool results\nappended\nto the thread", fontsize=6, color=TEAL, ha="right", va="center")

    # persistence and finalize
    box(ax, 0.1, 0.25, 3.0, 1.0, "SQLite checkpointer\nsaves every step", fc=NAVY_T, ec=NAVY, fs=6.6)
    box(ax, 3.5, 0.25, 4.9, 0.7, "", fc=ORG_T, ec=ORG)
    ax.text(5.95, 0.6, "step limit (24): finalize() closes dangling calls,\nanswers from gathered evidence, saves the thread", ha="center", va="center", fontsize=6.1, color=ORG)
    ax.add_patch(FancyArrowPatch((8.4, 0.6), (9.6, 0.6), arrowstyle="-", color=ORG, lw=0.9, ls="--"))
    ax.add_patch(FancyArrowPatch((9.6, 0.6), (9.6, 1.15), arrowstyle="-", color=ORG, lw=0.9, ls="--"))
    ax.text(9.8, 0.55, "on GraphRecursionError", fontsize=6, color=ORG, va="center")
    ax.add_patch(FancyArrowPatch((1.6, 1.25), (1.6, 4.1), arrowstyle="-", color=NAVY, lw=0.8, ls="--", shrinkA=0, shrinkB=0))
    ax.add_patch(FancyArrowPatch((1.6, 4.1), (3.0, 4.1), arrowstyle="-", color=NAVY, lw=0.8, ls="--", shrinkA=0, shrinkB=0))
    ax.add_patch(FancyArrowPatch((3.0, 4.1), (3.0, 4.75), arrowstyle="<|-|>", mutation_scale=6, color=NAVY, lw=0.8, ls="--", shrinkA=0, shrinkB=0))
    ax.text(1.75, 2.7, "thread\nload / save", fontsize=6, color=NAVY, va="center")
    save(fig, "fig_lld")


# ============================================================================ Fig 4 progression
def fig_progress():
    runs = ["full2", "full3", "full4", "full5"]
    labels = ["R1", "R2", "R3", "R4"]
    rez = [tally(r, "rezno") for r in runs]
    bare = tally("full5", "bare")
    assert bare == tally("full2", "bare") == tally("full4", "bare")
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 2.1))
    for ax, idx, title, top in zip(axes, [0, 1], ["Tasks passed (of 10)", "Tests passed (of 68)"], [10, 68]):
        vals = [x[idx] for x in rez]
        xs = range(len(runs))
        ax.bar(xs, vals, color=[TEAL if i == 3 else "#7fb8b2" for i in xs], width=0.62)
        ax.axhline(bare[idx], color=GRAY, lw=1.0, ls="--", label=f"plain Gemini ({bare[idx]})")
        ax.legend(loc="upper left", fontsize=6.2, frameon=False, handlelength=1.6, borderaxespad=0.1)
        for i, v in enumerate(vals):
            ax.text(i, v + top * 0.015, str(v), ha="center", va="bottom", fontsize=7, fontweight="bold" if i == 3 else "normal", bbox=dict(fc="white", ec="none", pad=0.6))
        ax.set_xticks(list(xs), labels)
        ax.set_ylim(0, top * 1.2)
        ax.set_title(title, fontsize=7.2)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(length=2, labelsize=6.8)
    axes[0].set_ylabel("Rezno, one run each", fontsize=7)
    fig.tight_layout(w_pad=1.0)
    save(fig, "fig_progress")


# ============================================================================ Fig 5 heatmap
def fig_heatmap():
    cols = [("bare", "full5", "Plain\nGemini"), ("rezno", "full2", "R1"), ("rezno", "full3", "R2"), ("rezno", "full4", "R3"), ("rezno", "full5", "R4")]
    fig, ax = plt.subplots(figsize=(3.45, 2.9))
    import numpy as np

    M = np.zeros((len(TASKS), len(cols)))
    ann = [[None] * len(cols) for _ in TASKS]
    for i, t in enumerate(TASKS):
        for j, (ag, run, _) in enumerate(cols):
            s = score(run, ag, t)
            if s == "ERR":
                M[i, j] = 0
                ann[i][j] = "ERR"
            else:
                M[i, j] = s / TOTAL[t]
                ann[i][j] = f"{s}/{TOTAL[t]}"
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("rz", ["#fdeee6", "#f5f1d9", "#bfe3de", TEAL])
    ax.imshow(M, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(len(TASKS)):
        for j in range(len(cols)):
            v = M[i, j]
            txt = ann[i][j]
            ax.text(j, i, txt, ha="center", va="center", fontsize=6.4, color="white" if v > 0.92 else INK, fontweight="bold" if txt == "ERR" else "normal")
    ax.set_xticks(range(len(cols)), [c[2] for c in cols], fontsize=6.6)
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(TASKS)), TASKS, fontsize=6.6)
    ax.tick_params(length=0)
    for k in range(len(cols) + 1):
        ax.axvline(k - 0.5, color="white", lw=1.2)
    for k in range(len(TASKS) + 1):
        ax.axhline(k - 0.5, color="white", lw=1.2)
    ax.axvline(0.5, color=INK, lw=1.0)
    for s in ax.spines.values():
        s.set_visible(False)
    save(fig, "fig_heatmap")


# ============================================================================ Fig 6 paper-search deep dive
def fig_ps():
    # tests passed out of 11 on paper-search, in the order the interventions were made
    # (ERR = the agent never produced an answer)
    series = [
        ("full2", "R1", "ERR", "baseline agent"),
        ("full3", "R2", 0, "step-limit fallback"),
        ("full4", "R3", 3, "repeat guard, caps,\nNOT FOUND rule"),
        ("ps_tune2", "a", 5, "cap 8, wider\nsnippets"),
        ("ps_tune3", "b", 4, ""),
        ("ps_digest1", "a", 9, "context digest"),
        ("ps_digest2", "b", 7, ""),
        ("ps_digest3", "c", 9, ""),
        ("full5", "R4", 11, "full-suite run"),
    ]
    # verify the numbers against the files
    chk = {"full2": R["full2"][("rezno", "paper-search")], "full3": R["full3"][("rezno", "paper-search")], "full4": R["full4"][("rezno", "paper-search")], "full5": R["full5"][("rezno", "paper-search")]}
    assert chk["full2"].get("error") and chk["full3"]["passed"] == 0 and chk["full4"]["passed"] == 3 and chk["full5"]["passed"] == 11
    for run, want in (("ps_tune2", 5), ("ps_tune3", 4), ("ps_digest1", 9), ("ps_digest2", 7), ("ps_digest3", 9)):
        got = json.load(open(RUNS / f"{run}.json"))[0]["passed"]
        assert got == want, (run, got, want)

    fig, ax = plt.subplots(figsize=(3.45, 2.35))
    stage_color = {0: ORG, 1: ORG, 2: "#d9893b", 3: "#7fb8b2", 4: "#7fb8b2", 5: TEAL, 6: TEAL, 7: TEAL, 8: TEAL}
    for i, (_, lab, v, note) in enumerate(series):
        if v == "ERR":
            ax.bar(i, 1.0, color="none", edgecolor=ORG, hatch="////", lw=0.6, width=0.7)
            ax.text(i, 1.25, "ERR", ha="center", va="bottom", fontsize=6.4, color=ORG, fontweight="bold")
        else:
            ax.bar(i, v if v else 0.12, color=stage_color[i], width=0.7)
            ax.text(i, (v if v else 0.12) + 0.2, str(v), ha="center", va="bottom", fontsize=6.8)
    ax.axhline(0, color=INK, lw=0.6)
    ax.set_xticks(range(len(series)), [s[1] for s in series], fontsize=6.4)
    ax.set_ylim(0, 12.8)
    ax.set_yticks([0, 3, 6, 9, 11])
    ax.set_ylabel("tests passed (of 11)", fontsize=7)
    ax.tick_params(length=2, labelsize=6.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    # stage brackets
    stages = [(0, 1, "before\nfixes", ORG), (2, 2, "guards", "#d9893b"), (3, 4, "wider\nview", "#4f9c95"), (5, 8, "digest", TEAL)]
    for a, b, lab, c in stages:
        ax.text((a + b) / 2, 12.15, lab, ha="center", va="center", fontsize=6.0, color=c, fontweight="bold", linespacing=0.95)
    save(fig, "fig_paperSearch")


# ============================================================================ Fig 7 query style
def fig_query():
    # rank of the target paper in the top-20 table (None = outside the table); from the retrieval probe
    items = [("ProxyCLIP", 8, 12), ("Open3DIS", None, 1), ("UniGeoSeg", None, 18), ("Object-VOS", 2, 2), ("EOV-Seg", 7, 3)]
    fig, ax = plt.subplots(figsize=(3.45, 1.95))
    OUTSIDE = 22.5
    for i, (name, q, p) in enumerate(items):
        y = len(items) - 1 - i
        qv = OUTSIDE if q is None else q
        ax.plot([qv, p], [y, y], color=GRID, lw=2.2, zorder=1)
        ax.scatter([qv], [y], s=26, color="white", edgecolor=ORG, lw=1.1, zorder=3, marker="o")
        if q is not None and q != p:
            ax.text(qv + (0.0), y + 0.28, str(q), fontsize=6.3, color=ORG, ha="center")
        ax.scatter([p], [y], s=26, color=TEAL, zorder=3)
        ax.text(p, y + 0.28, str(p) if q != p else f"{p} (both)", fontsize=6.3, color=TEAL, ha="center")
    ax.set_yticks(range(len(items)), [x[0] for x in items][::-1], fontsize=6.8)
    ax.set_xlim(0, 24.5)
    ax.set_xticks([1, 5, 10, 15, 20, OUTSIDE], ["1", "5", "10", "15", "20", "not in\ntop 20"], fontsize=6.4)
    ax.axvline(20.5, color=MUTE, lw=0.6, ls=":")
    ax.set_xlabel("rank of the target paper (lower is better)", fontsize=7)
    ax.tick_params(length=2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(
        handles=[
            plt.Line2D([], [], marker="o", color="none", markerfacecolor="white", markeredgecolor=ORG, label="quoted phrases", markersize=5),
            plt.Line2D([], [], marker="o", color="none", markerfacecolor=TEAL, markeredgecolor=TEAL, label="plain keywords", markersize=5),
        ],
        loc="lower left",
        fontsize=6.3,
        frameon=False,
        bbox_to_anchor=(-0.02, 1.0),
        ncol=2,
        handletextpad=0.2,
        columnspacing=1.0,
    )
    save(fig, "fig_query")


# ============================================================================ Fig 8 latency
def fig_latency():
    fig, ax = plt.subplots(figsize=(3.45, 2.5))
    import numpy as np

    y = np.arange(len(TASKS))[::-1]
    rez = [R["full5"][("rezno", t)]["seconds"] for t in TASKS]
    bare = [R["full5"][("bare", t)]["seconds"] for t in TASKS]
    ntools = [len(R["full5"][("rezno", t)].get("meta", {}).get("tools", [])) for t in TASKS]
    h = 0.36
    ax.barh(y + h / 2, bare, height=h, color=GRAY, label="plain Gemini")
    ax.barh(y - h / 2, rez, height=h, color=TEAL, label="Rezno")
    for yy, r, b, n in zip(y, rez, bare, ntools):
        if n:
            ax.text(max(r, b) + 3, yy - h / 2, f"{n} call" + ("s" if n > 1 else ""), va="center", fontsize=5.8, color=TEAL)
    ax.set_yticks(y, TASKS, fontsize=6.4)
    ax.set_xlabel("wall-clock seconds (final run)", fontsize=7)
    ax.set_xlim(0, 185)
    ax.tick_params(length=2, labelsize=6.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=6.5, frameon=False, loc="lower right")
    save(fig, "fig_latency")


if __name__ == "__main__":
    print("tallies:", {r: tally(r, "rezno") for r in R}, "bare:", tally("full5", "bare"))
    fig_forgetting()
    fig_hld()
    fig_lld()
    fig_progress()
    fig_heatmap()
    fig_ps()
    fig_query()
    fig_latency()

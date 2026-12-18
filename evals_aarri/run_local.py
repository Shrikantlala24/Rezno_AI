"""Run AARRI-Bench text tasks without Docker: rebuild each task's /app in a temp folder,
let an agent write its output files there, then run the task's own pytest file.

This is a fallback for machines where Docker is unavailable. It follows the benchmark's own
files (Dockerfile COPY/RUN lines, instruction.md, tests/test_outputs.py); the only change is that
the three container paths /app, /tests and /logs are remapped into the sandbox folder.

usage: python run_local.py --agents rezno bare --tasks citation-integrity cite-misuse ...
"""

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from core import FILE_RE, MAX_FILE_BYTES, MAX_TOTAL_BYTES, PROMPT, bare_ask, rezno_ask

HERE = Path(__file__).resolve().parent
TASKS = HERE / "bench" / "tasks"
RUNS = HERE / "runs"
SKIP_RUN = re.compile(r"apt-get|pip3? install|useradd|adduser|chown|curl |wget|git clone|npm |conda")
AGENTS = {"rezno": rezno_ask, "bare": bare_ask}
def _git_bash() -> str:
    """Git Bash, not the `bash` on PATH (on Windows that is the WSL launcher)."""
    for cand in (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "bin" / "bash.exe",
                 Path("C:/Program Files/Git/bin/bash.exe")):
        if cand.exists():
            return str(cand)
    return "bash"


BASH = _git_bash()


def _under(root: Path, p: str, workdir: Path) -> Path:
    return root / p.lstrip("/") if p.startswith("/") else workdir / p


def build_sandbox(task: Path, root: Path) -> None:
    """Replay the task Dockerfile's WORKDIR / COPY / RUN-printf steps inside root/."""
    env_dir = task / "environment"
    workdir = root / "app"
    workdir.mkdir(parents=True, exist_ok=True)
    instructions: list[str] = []
    buf = ""
    for raw in (env_dir / "Dockerfile").read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        instructions.append((buf + line).strip())
        buf = ""
    for ins in instructions:
        if not ins or ins.startswith("#"):
            continue
        op, _, rest = ins.partition(" ")
        op = op.upper()
        if op == "WORKDIR":
            workdir = _under(root, rest.strip(), workdir)
            workdir.mkdir(parents=True, exist_ok=True)
        elif op == "COPY":
            parts = [x for x in rest.split() if not x.startswith("--")]
            *srcs, dst = parts
            target = _under(root, dst, workdir)
            for s in srcs:
                src = env_dir / s
                if src.is_dir():
                    shutil.copytree(src, target, dirs_exist_ok=True)
                else:
                    if dst.endswith("/") or target.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, target / src.name)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, target)
        elif op == "RUN":
            if SKIP_RUN.search(rest):
                continue
            # Run from the sandbox root with relative paths (the real path contains spaces).
            cmd = rest.replace("/app", "./app").replace("/tests", "./tests")
            subprocess.run([BASH, "-c", cmd], cwd=root, check=False, capture_output=True, timeout=120)


def read_files(app: Path) -> str:
    parts, total = [], 0
    for f in sorted(p for p in app.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        try:
            data = f.read_bytes()[:MAX_FILE_BYTES]
        except OSError:
            continue
        if b"\x00" in data:
            continue
        label = "/app/" + f.relative_to(app).as_posix()
        if total > MAX_TOTAL_BYTES:
            parts.append(f"===== {label} =====\n(omitted: size budget reached)")
            continue
        text = data.decode("utf-8", errors="replace")
        total += len(text)
        parts.append(f"===== {label} =====\n{text}")
    return "\n\n".join(parts) or "(no files)"


def grade(task: Path, root: Path) -> dict:
    tests = root / "tests"
    shutil.copytree(task / "tests", tests, dirs_exist_ok=True)
    (root / "logs" / "verifier").mkdir(parents=True, exist_ok=True)
    code = (tests / "test_outputs.py").read_text(encoding="utf-8")
    code = re.sub(r"""(["'])/(app|tests|logs)(?=[/"'])""", lambda m: f"{m.group(1)}{root.as_posix()}/{m.group(2)}", code)
    patched = tests / "test_outputs_local.py"
    patched.write_text(code, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(patched), "-rA", "-q", "--tb=line", "-p", "no:cacheprovider"],
        cwd=root, capture_output=True, text=True, timeout=300,
    )
    out = proc.stdout + proc.stderr
    passed = re.findall(r"^PASSED\s+\S*::(\S+)", out, re.M)
    failed = re.findall(r"^FAILED\s+\S*::(\S+)(?:\s+-\s+(.*))?$", out, re.M)
    return {
        "reward": 1 if proc.returncode == 0 else 0,
        "passed": len(passed),
        "failed": len(failed),
        "failures": [{"test": n, "why": (w or "").strip()[:240]} for n, w in failed],
        "pytest_tail": out[-1800:],
    }


async def run_one(agent: str, name: str, out_root: Path, timeout: int) -> dict:
    task = TASKS / name
    root = out_root / agent / name / "sandbox"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    t0 = time.time()
    rec: dict = {"agent": agent, "task": name}
    try:
        build_sandbox(task, root)
        instruction = (task / "instruction.md").read_text(encoding="utf-8").strip()
        question = PROMPT.format(instruction=instruction, files=read_files(root / "app"))
        answer, meta = "", {}
        for attempt in range(1, 5):
            try:
                answer, meta = await asyncio.wait_for(AGENTS[agent](question), timeout=timeout)
                break
            except Exception as exc:  # rate limits are infrastructure, not a verdict on the agent
                transient = re.search(r"429|RateLimit|rate limit|ResourceExhausted|503|timed out|ReadError|ConnectError|RemoteProtocolError|aborted|reset by peer", str(exc), re.I)
                if not transient or attempt == 4:
                    raise
                print(f"[{agent:5}] {name}: transient error, retry {attempt} in {45 * attempt}s", flush=True)
                await asyncio.sleep(45 * attempt)
        meta["attempts"] = attempt
        (root.parent / "answer.txt").write_text(answer, encoding="utf-8")
        written = []
        for path, content in FILE_RE.findall(answer):
            path = path.strip()
            if not path.startswith("/app/"):
                continue
            dest = root / path.lstrip("/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            written.append(path)
        rec.update(meta=meta, files_written=written, answer_chars=len(answer))
        rec.update(grade(task, root))
    except Exception as exc:  # a crashed or timed-out run counts as a failed task
        rec.update(error=f"{exc.__class__.__name__}: {exc}", reward=0, passed=0, failed=0, failures=[])
    rec["seconds"] = round(time.time() - t0)
    (out_root / agent / name / "result.json").write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    flag = "PASS" if rec.get("reward") else "fail"
    print(f"[{agent:5}] {name:28} {flag}  tests {rec.get('passed', 0)}/{rec.get('passed', 0) + rec.get('failed', 0)}  {rec['seconds']}s"
          + (f"  ERROR {rec['error'][:80]}" if rec.get("error") else ""), flush=True)
    return rec


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agents", nargs="+", default=["rezno", "bare"], choices=list(AGENTS))
    ap.add_argument("--tasks", nargs="+", required=True)
    ap.add_argument("--out", default=time.strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()
    out_root = RUNS / args.out
    sem = asyncio.Semaphore(args.concurrency)

    async def guarded(a: str, t: str) -> dict:
        async with sem:
            return await run_one(a, t, out_root, args.timeout)

    results = await asyncio.gather(*(guarded(a, t) for t in args.tasks for a in args.agents))
    (out_root / "summary.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"\nresults in {out_root}")


if __name__ == "__main__":
    asyncio.run(main())

"""Harbor adapters that let Rezno (and a no-tools baseline) take AARRI-Bench tasks.

Harbor's reference agents drive a shell inside the task container. Rezno is a chat agent with
search tools and no shell, so these adapters do the I/O for it:

  1. read every text file under /app in the container,
  2. hand the task instruction plus those files to the agent as ONE question,
  3. ask the agent to return each output file between <<<FILE path>>> ... <<<END>>> markers,
  4. write those files into the container so the task's own pytest grader can score them.

The adapter adds no reasoning of its own: whatever ends up in the files was written by the agent.

  ReznoAgent      the full Rezno backend (/api/agent): LangGraph loop, paper search, verification.
  BareModelAgent  the same Gemini model called directly with the same prompt and no tools.
                  Comparing the two shows what Rezno's tools and prompt add (or cost).
"""

import base64
import json
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from core import FILE_RE, MAX_FILE_BYTES, MAX_TOTAL_BYTES, PROMPT, bare_ask, rezno_ask

class _TaskAgent(BaseAgent):
    @staticmethod
    def name() -> str:  # overridden
        return "rezno-adapter"

    def version(self) -> str | None:
        return "0.1"

    async def setup(self, environment: BaseEnvironment) -> None:
        return None

    async def _read_files(self, environment: BaseEnvironment) -> str:
        listing = await environment.exec(
            "find /app -type f ! -name '*.pyc' ! -path '*/__pycache__/*' -size -300k | sort", timeout_sec=60
        )
        parts: list[str] = []
        total = 0
        for path in (listing.stdout or "").split():
            if total > MAX_TOTAL_BYTES:
                parts.append(f"===== {path} =====\n(omitted: size budget reached)")
                continue
            res = await environment.exec(f"head -c {MAX_FILE_BYTES} '{path}'", timeout_sec=60)
            text = res.stdout or ""
            if "\x00" in text:
                continue  # binary
            total += len(text)
            parts.append(f"===== {path} =====\n{text}")
        return "\n\n".join(parts) if parts else "(no files)"

    async def _write(self, environment: BaseEnvironment, path: str, content: str) -> None:
        b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        folder = path.rsplit("/", 1)[0] or "/"
        await environment.exec(
            f"mkdir -p '{folder}' && echo '{b64}' | base64 -d > '{path}'", timeout_sec=60
        )

    async def ask(self, question: str) -> tuple[str, dict]:  # pragma: no cover - implemented below
        raise NotImplementedError

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        files = await self._read_files(environment)
        question = PROMPT.format(instruction=instruction.strip(), files=files)
        answer, meta = await self.ask(question)

        log_dir = Path(self.logs_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "answer.txt").write_text(answer, encoding="utf-8")
        (log_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        blocks = FILE_RE.findall(answer)
        for path, content in blocks:
            await self._write(environment, path.strip(), content)
        meta["files_written"] = [p.strip() for p, _ in blocks]
        (log_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


class ReznoAgent(_TaskAgent):
    @staticmethod
    def name() -> str:
        return "rezno"

    async def ask(self, question: str) -> tuple[str, dict]:
        return await rezno_ask(question)


class BareModelAgent(_TaskAgent):
    @staticmethod
    def name() -> str:
        return "bare-gemini"

    async def ask(self, question: str) -> tuple[str, dict]:
        return await bare_ask(question)

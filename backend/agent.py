"""The research agent: one LangGraph loop (model -> tools -> model ...) with saved threads.

The loop ends when the model answers without calling a tool. State is a list of messages
saved per `thread_id` by a SQLite checkpointer, so the browser no longer re-sends history.
"""

import os
import sqlite3
from typing import Any

from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

import artifacts
from llm import get_llm
from tools import TOOLS

SYSTEM = """You are Rezno, a research assistant for scientific literature.

How to work:
- For a new research topic: call search_papers with a precise keyword query. If the results look off-topic or thin, search again with different words. Then call analyze_papers to get evidence, and build_graph when the user wants a map of the field or how ideas relate.
- For follow-up questions about papers you already found: use read_paper or analyze_papers on the existing table. Do not search again unless the topic changes.
- For general questions that papers cannot answer, use web_search (the user is asked first). For trivial chat, answer directly.
- Never invent papers, authors, numbers or quotes. Every claim about a paper must come from a tool result.

Answer style:
- Cite papers inline with their id in square brackets exactly as shown in tool results, for example [2405.17357v3] or [2204.09179v3, 1312.4314v3]. Cite only ids that appeared in tool results.
- Quote evidence only from claims marked VERIFIED.
- If a source failed (for example rate limited), say so in one short line.
- {length}
- Plain text. No emoji."""

LENGTHS = {
    "brief": "Keep the answer to 2-3 sentences.",
    "standard": "Keep the answer to one short paragraph, about 5 sentences.",
    "detailed": "Give a structured answer of several short paragraphs.",
}


def _compact(messages: list) -> list:
    """Context engineering: keep only the latest tool results in full.

    Older tool results are replaced by a stub; the model can call read_paper or
    analyze_papers again if it needs that detail.
    """
    tool_idx = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
    stale = set(tool_idx[:-4])
    out = []
    for i, m in enumerate(messages):
        if i in stale and len(str(m.content)) > 400:
            out.append(
                ToolMessage(
                    content="[older tool result removed to save space; call the tool again if needed]",
                    tool_call_id=m.tool_call_id,
                    name=m.name,
                )
            )
        else:
            out.append(m)
    return out


_agent: Any = None


def get_agent() -> Any:
    global _agent
    if _agent is not None:
        return _agent
    llm = get_llm().bind_tools(TOOLS)

    def model_node(state: MessagesState, config: RunnableConfig) -> dict:
        settings = config.get("configurable", {}).get("settings", {})
        length = LENGTHS.get(settings.get("response_length", "standard"), LENGTHS["standard"])
        messages = [SystemMessage(SYSTEM.format(length=length))] + _compact(state["messages"])
        return {"messages": [llm.invoke(messages, config)]}

    graph = StateGraph(MessagesState)
    graph.add_node("model", model_node)
    graph.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition)
    graph.add_edge("tools", "model")

    os.makedirs(artifacts.DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(artifacts.DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    _agent = graph.compile(checkpointer=SqliteSaver(conn))
    return _agent

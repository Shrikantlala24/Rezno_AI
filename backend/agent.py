"""The research agent: one LangGraph loop (model -> tools -> model ...) with saved threads.

The loop ends when the model answers without calling a tool. State is a list of messages
saved per `thread_id` by a SQLite checkpointer, so the browser no longer re-sends history.
"""

import os
import sqlite3
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

import artifacts
from llm import get_llm
from tools import TOOLS

SYSTEM = """You are Rezno, a research assistant for scientific literature.

How to work:
- Decide first whether tools are needed at all. If the user gave you the material to work from (documents, drafts, reviews, files pasted into the message), do the task from that material and do NOT search for it; use tools only for a specific fact the material lacks. For trivial chat, answer directly.
- For a new research topic: call search_papers with a short plain keyword query (3-8 words, NO quotation marks, no full sentences). If the results look off-topic or thin, search once more with different words, then work with what you have. Then call analyze_papers to get evidence, and build_graph when the user wants a map of the field or how ideas relate.
- To identify a paper from a description, search with its distinctive technical terms (method names, task, dataset), not the whole description, and compare the top results against the description.
- For follow-up questions about papers you already found: use read_paper or analyze_papers on the existing table. Do not search again unless the topic changes.
- For questions that papers cannot answer (news, products, people, documentation, anything recent), use the web tools (Tavily; the user is asked first): web_search to find, extract_webpages to read a page in full, crawl_website only when a whole site is needed. Call them one at a time. If a web tool returns no results, do not repeat it.
- Never repeat a tool call that already returned nothing or already ran; change the query or answer from what you have.
- Never invent papers, authors, numbers or quotes. Every claim about a paper must come from a tool result.

Answer style:
- Cite papers inline with their id in square brackets exactly as shown in tool results, for example [2405.17357v3] or [2204.09179v3, 1312.4314v3]. Cite only ids that appeared in tool results.
- Quote evidence only from claims marked VERIFIED.
- If a source failed (for example rate limited), say so in one short line.
- If the user or task specifies an exact output format (a file layout, line count, JSON fields, a required first line), follow it exactly, even when it conflicts with the style rules here.
- {length}
- Plain text. No emoji."""

FINALIZE = """You have run out of tool steps. Give your best final answer NOW, using only what the tool results above already contain. Do not call tools. If something you were asked for could not be found, say plainly what is missing instead of guessing. Follow the same style and format rules as before."""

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


def _answer_length(config: RunnableConfig) -> str:
    settings = config.get("configurable", {}).get("settings", {})
    return LENGTHS.get(settings.get("response_length", "standard"), LENGTHS["standard"])


def finalize(agent: Any, config: RunnableConfig) -> str:
    """The step limit was hit: answer from what was gathered, and repair the saved thread.

    The model's last message may be a tool call that never got a result; left as is, the next message
    on this thread would fail. So that call is closed with a "skipped" result, and the final answer
    is saved to the thread like any other turn.
    """
    messages = list(agent.get_state(config).values.get("messages", []))
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    last = messages[-1] if messages else None
    closing: list = []
    if isinstance(last, AIMessage) and last.tool_calls:
        closing = [
            ToolMessage(content="Skipped: the step limit was reached.", tool_call_id=c["id"], name=c["name"])
            for c in last.tool_calls
            if c["id"] not in answered
        ]
    history = messages + closing
    reply = get_llm().invoke(
        [SystemMessage(SYSTEM.format(length=_answer_length(config)))] + _compact(history) + [HumanMessage(FINALIZE)]
    )
    text = str(reply.text).strip()
    agent.update_state(config, {"messages": closing + [AIMessage(content=text)]})
    return text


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

"""Context-window budgeting for small local models.

Builds a bounded prompt from: a system policy header, the most recent
transcript messages for the active task, and the top-k FTS matches from
persistent memory (decisions/lessons/older messages) relevant to the
current step — trimmed to a configurable token budget so it fits in a
local model's limited context window (e.g. 4k-32k tokens).
"""
from __future__ import annotations

from dataclasses import dataclass

from agent.memory.store import MemoryStore
from agent.providers.base import ChatMessage

# Very rough, backend-independent heuristic: ~4 characters per token.
CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


@dataclass
class ContextBudget:
    max_tokens: int = 6000
    retrieval_top_k: int = 8


SYSTEM_POLICY = (
    "You are a local autonomous coding agent operating inside a sandboxed "
    "project directory. You can only act through the provided tools: "
    "read_file, write_file, list_dir, run_command, git_*, run_tests. "
    "Respond with a single JSON object describing exactly one next action: "
    '{"action": "<tool_name>", "args": {...}, "done": false, "message": "..."} '
    'or {"action": "done", "message": "..."} when the task is complete. '
    "Never invent file contents you have not read when editing existing files."
)


def build_context(
    store: MemoryStore,
    project_id: int,
    task_id: int,
    current_goal: str,
    repo_summary: str,
    budget: ContextBudget,
) -> list[ChatMessage]:
    messages: list[ChatMessage] = [ChatMessage(role="system", content=SYSTEM_POLICY)]

    remaining = budget.max_tokens
    remaining -= estimate_tokens(SYSTEM_POLICY)

    if repo_summary:
        trimmed = _fit(repo_summary, remaining // 3)
        messages.append(ChatMessage(role="system", content=f"Repo summary:\n{trimmed}"))
        remaining -= estimate_tokens(trimmed)

    relevant = store.search_memory(project_id, current_goal, top_k=budget.retrieval_top_k)
    if relevant:
        joined = "\n".join(f"- [{r['source']}] {r['content']}" for r in relevant)
        trimmed = _fit(joined, remaining // 3)
        messages.append(
            ChatMessage(role="system", content=f"Relevant project memory:\n{trimmed}")
        )
        remaining -= estimate_tokens(trimmed)

    history = store.get_messages(task_id)
    history_text_budget = max(remaining, 200)
    kept: list[ChatMessage] = []
    used = 0
    for row in reversed(history):
        cost = estimate_tokens(row["content"])
        if used + cost > history_text_budget:
            break
        kept.append(ChatMessage(role=row["role"], content=row["content"]))
        used += cost
    kept.reverse()
    messages.extend(kept)

    messages.append(ChatMessage(role="user", content=current_goal))
    return messages


def _fit(text: str, token_budget: int) -> str:
    max_chars = max(0, token_budget) * CHARS_PER_TOKEN
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n...[truncated]"

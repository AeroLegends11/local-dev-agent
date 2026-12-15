"""Planner: turns context + goal into a single structured tool-call step.

The planner is intentionally "dumb": it makes one provider call and parses
exactly one JSON action object. All judgement about whether the action is
safe/allowed lives in `agent.tools.policy`, not here. This keeps behavior
testable with a MockProvider that returns scripted JSON strings.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from agent.providers.base import ChatMessage, ModelProvider

VALID_ACTIONS = {
    "read_file", "write_file", "list_dir", "delete_file",
    "run_command", "git_status", "git_diff", "git_add", "git_commit", "git_log",
    "run_tests", "done",
}


@dataclass
class PlannedStep:
    action: str
    args: dict
    message: str
    done: bool


class PlannerError(ValueError):
    pass


def plan_next_step(
    provider: ModelProvider, messages: list[ChatMessage], model: str, num_ctx: int | None = None
) -> PlannedStep:
    response = provider.chat(messages, model=model, num_ctx=num_ctx)
    return parse_step(response.content)


def parse_step(raw_content: str) -> PlannedStep:
    text = raw_content.strip()
    # Tolerate models that wrap JSON in a markdown fence.
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PlannerError(f"Planner did not return valid JSON: {exc}\nRaw: {raw_content[:500]}")

    action = data.get("action")
    if action not in VALID_ACTIONS:
        raise PlannerError(f"Planner returned unknown action: {action!r}")

    return PlannedStep(
        action=action,
        args=data.get("args", {}) or {},
        message=data.get("message", ""),
        done=bool(data.get("done", action == "done")),
    )

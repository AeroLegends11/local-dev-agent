"""The autonomous execution loop.

Pulls (or resumes) a task, repeatedly asks the planner for the next step,
validates/executes it through the sandboxed tools, records a checkpoint,
and stops when the planner says `done`, a budget is exceeded, or the task
is cancelled. Designed to be safely interruptible and resumable: all state
needed to continue lives in SQLite via `MemoryStore`.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from agent.config import Settings
from agent.core.context import ContextBudget, build_context
from agent.core.planner import PlannerError, plan_next_step
from agent.core.task import Budget
from agent.memory.store import MemoryStore
from agent.providers.base import ModelProvider
from agent.repo_index.indexer import build_repo_summary_text
from agent.tools.filesystem import FilesystemTool
from agent.tools.git_tool import GitTool
from agent.tools.policy import ApprovalRequired
from agent.tools.terminal import TerminalTool

logger = logging.getLogger("agent.executor")


@dataclass
class StepLogEntry:
    step_index: int
    action: str
    detail: str
    ok: bool


class ExecutionCancelled(Exception):
    pass


class AgentExecutor:
    def __init__(
        self,
        settings: Settings,
        provider: ModelProvider,
        store: MemoryStore,
        project_root: str,
        project_id: int,
    ):
        self.settings = settings
        self.provider = provider
        self.store = store
        self.project_root = project_root
        self.project_id = project_id
        self.fs = FilesystemTool(project_root)
        self.terminal = TerminalTool(project_root)
        self.git = GitTool(project_root)

    def run_task(
        self,
        task_id: int,
        goal: str,
        *,
        auto_approve_destructive: bool = False,
        is_cancelled=lambda: False,
    ) -> list[StepLogEntry]:
        self.store.update_task_status(task_id, "running")
        task = self.store.get_task(task_id)
        budget = Budget(max_steps=task["max_steps"], max_seconds=task["max_seconds"])
        budget.steps_taken = task["steps_taken"]

        log: list[StepLogEntry] = []
        repo_summary = build_repo_summary_text(self.store, self.project_id)
        ctx_budget = ContextBudget(
            max_tokens=self.settings.max_context_tokens,
            retrieval_top_k=self.settings.retrieval_top_k,
        )

        self.store.add_message(task_id, "user", goal)

        while True:
            if is_cancelled():
                self.store.update_task_status(task_id, "cancelled", budget.steps_taken)
                break

            exceeded, reason = budget.exceeded()
            if exceeded:
                self.store.add_message(task_id, "system", f"Stopping: {reason}")
                self.store.update_task_status(task_id, "paused", budget.steps_taken)
                break

            messages = build_context(
                self.store, self.project_id, task_id, goal, repo_summary, ctx_budget
            )
            try:
                step = plan_next_step(
                    self.provider, messages, model=self.settings.default_model,
                    num_ctx=self.settings.num_ctx,
                )
            except PlannerError as exc:
                log.append(StepLogEntry(budget.steps_taken, "parse_error", str(exc), ok=False))
                self.store.add_message(task_id, "system", f"Planner error: {exc}")
                self.store.update_task_status(task_id, "failed", budget.steps_taken)
                break

            self.store.add_message(task_id, "assistant", step.message or step.action)

            if step.action == "done":
                log.append(StepLogEntry(budget.steps_taken, "done", step.message, ok=True))
                self.store.update_task_status(task_id, "done", budget.steps_taken)
                break

            try:
                detail = self._execute_step(task_id, step.action, step.args, auto_approve_destructive)
                log.append(StepLogEntry(budget.steps_taken, step.action, detail, ok=True))
                self.store.add_message(task_id, "tool", detail)
            except ApprovalRequired as exc:
                detail = f"Approval required: {exc}"
                log.append(StepLogEntry(budget.steps_taken, step.action, detail, ok=False))
                self.store.add_message(task_id, "system", detail)
                self.store.update_task_status(task_id, "paused", budget.steps_taken)
                break
            except Exception as exc:  # noqa: BLE001 - surfaced to the loop/UI, not crashed
                detail = f"Error executing {step.action}: {exc}"
                log.append(StepLogEntry(budget.steps_taken, step.action, detail, ok=False))
                self.store.add_message(task_id, "tool", detail)

            budget.record_step()
            self.store.save_checkpoint(task_id, budget.steps_taken, {"goal": goal})
            self.store.update_task_status(task_id, "running", budget.steps_taken)

        return log

    def _execute_step(
        self, task_id: int, action: str, args: dict, auto_approve: bool
    ) -> str:
        if action == "read_file":
            return self.fs.read_file(args["path"])
        if action == "write_file":
            result = self.fs.write_file(args["path"], args.get("content", ""), approved=auto_approve)
            self.store.record_file_change(task_id, result.path, result.previous_content, True)
            return f"Wrote {result.bytes_written} bytes to {result.path}"
        if action == "delete_file":
            previous = self.fs.delete_file(args["path"], approved=auto_approve)
            self.store.record_file_change(task_id, args["path"], previous, True)
            return f"Deleted {args['path']}"
        if action == "list_dir":
            return ", ".join(self.fs.list_dir(args.get("path", ".")))
        if action == "run_command":
            result = self.terminal.run(
                args["command"], approved=auto_approve, timeout_seconds=args.get("timeout_seconds")
            )
            return f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        if action == "run_tests":
            command = args.get("command", "pytest -q")
            result = self.terminal.run(command, approved=True, timeout_seconds=args.get("timeout_seconds", 300))
            return f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        if action == "git_status":
            return self.git.status().stdout
        if action == "git_diff":
            return self.git.diff(args.get("path")).stdout
        if action == "git_add":
            return self.git.add(args.get("path", ".")).stdout
        if action == "git_commit":
            return self.git.commit(args.get("message", "Agent commit")).stdout
        if action == "git_log":
            return self.git.log(args.get("max_count", 20)).stdout
        raise ValueError(f"Unsupported action: {action}")

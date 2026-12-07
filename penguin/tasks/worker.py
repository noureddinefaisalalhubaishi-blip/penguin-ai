"""The worker: the thing that actually moves a task forward.

The queue alone only stores states; without a worker a task sits in ``queued``
forever. This worker claims one task, resumes at the first step that is not
``done`` — so a restart continues where it stopped instead of starting over —
and asks a *runner* to perform each step.

The runner is supplied by the caller on purpose. PENGUIN's planner does not fill
a tool call's arguments, so nothing in this module can execute a tool step on its
own; pretending otherwise would be a fake feature. What the worker guarantees is
the bookkeeping around a runner:

- a step is marked ``done`` only when the runner says it succeeded;
- a step that needs an approval parks the task as ``waiting_approval`` and stops;
- a step that fails fails the task with the reason kept;
- after a restart, work resumes at the first step that was not completed;
- resuming never skips an approval: the engine is still what runs the tool.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from penguin.tasks.queue import Task, TaskQueue, TaskStep

STEP_DONE = "done"
STEP_NEEDS_APPROVAL = "needs_approval"
STEP_FAILED = "failed"

StepRunner = Callable[[Task, TaskStep], str]


@dataclass(frozen=True)
class WorkerReport:
    task: str | None = None
    outcome: str = "idle"  # idle | done | waiting_approval | failed | paused
    steps_done: int = 0
    note: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "task": self.task,
            "outcome": self.outcome,
            "steps_done": self.steps_done,
            "note": self.note,
        }


class TaskWorker:
    def __init__(
        self,
        queue: TaskQueue,
        run_step: StepRunner,
        max_steps_per_run: int = 25,
    ) -> None:
        self.queue = queue
        self.run_step = run_step
        self.max_steps_per_run = max_steps_per_run

    def first_pending(self, task: Task) -> TaskStep | None:
        for step in task.steps:
            if step.status != STEP_DONE:
                return step
        return None

    def run_once(self) -> WorkerReport:
        """Claim one queued task and run it from its first unfinished step."""
        task = self.queue.claim()
        if task is None:
            return WorkerReport()
        return self.run_task(task)

    def run_task(self, task: Task) -> WorkerReport:
        done = 0
        for _ in range(self.max_steps_per_run):
            step = self.first_pending(task)
            if step is None:
                finished = self.queue.finish(task.id, "done", "every step completed")
                return WorkerReport(
                    task=task.id,
                    outcome="done",
                    steps_done=done,
                    note=finished.note if finished else "",
                )
            self.queue.step(task.id, step.position, "running")
            try:
                outcome = self.run_step(task, step)
            except Exception as error:  # noqa: BLE001 - a failed step, not a crash
                self.queue.step(task.id, step.position, "failed")
                self.queue.finish(
                    task.id, "failed", f"step {step.position} raised {type(error).__name__}"
                )
                return WorkerReport(
                    task=task.id,
                    outcome="failed",
                    steps_done=done,
                    note=f"step {step.position} raised {type(error).__name__}",
                )

            if outcome == STEP_DONE:
                self.queue.step(task.id, step.position, STEP_DONE)
                done += 1
                task = self.queue.get(task.id)
                continue

            if outcome == STEP_NEEDS_APPROVAL:
                self.queue.step(task.id, step.position, "pending")
                self.queue.wait_for_approval(
                    task.id, f"step {step.position} needs the owner's approval"
                )
                return WorkerReport(
                    task=task.id,
                    outcome="waiting_approval",
                    steps_done=done,
                    note=f"step {step.position} needs an approval",
                )

            reason = outcome.split(":", 1)[1] if ":" in outcome else "the step failed"
            self.queue.step(task.id, step.position, STEP_FAILED)
            self.queue.finish(task.id, "failed", reason.strip())
            return WorkerReport(
                task=task.id, outcome="failed", steps_done=done, note=reason.strip()
            )
        return WorkerReport(
            task=task.id,
            outcome="paused",
            steps_done=done,
            note=f"stopped after {self.max_steps_per_run} steps this run",
        )

    def resume_after_approval(self, task_id: str) -> WorkerReport:
        """Put a parked task back in the queue and continue at its first step."""
        task = self.queue.get(task_id)
        if task is None:
            return WorkerReport(outcome="idle", note="no such task")
        if task.status != "waiting_approval":
            return WorkerReport(
                task=task_id, outcome="idle", note=f"the task is {task.status}"
            )
        requeued = self.queue.resume(task_id)
        if requeued is None:
            return WorkerReport(task=task_id, outcome="idle", note="the task did not resume")
        return self.run_task(requeued)

    def run_until_idle(self, limit: int = 10) -> list[WorkerReport]:
        reports: list[WorkerReport] = []
        for _ in range(limit):
            report = self.run_once()
            reports.append(report)
            if report.outcome in {"idle", "waiting_approval", "failed"}:
                break
        return reports

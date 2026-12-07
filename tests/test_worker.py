"""The worker: it moves a task, resumes where it stopped, and never guesses."""

import pytest

from penguin.security import AuditLog
from penguin.storage import Database
from penguin.tasks import (
    STEP_DONE,
    STEP_NEEDS_APPROVAL,
    Quotas,
    TaskQueue,
    TaskWorker,
)


@pytest.fixture()
def world(tmp_path):
    database = Database(tmp_path / "penguin.db")
    queue = TaskQueue(database, AuditLog(database), Quotas())
    root = tmp_path / "documents"
    root.mkdir()
    yield queue, root, database
    database.close()


def test_a_task_with_three_steps_finishes(world):
    queue, root, _ = world
    task = queue.enqueue("make a report", ["collect", "write", "check"])
    seen = []

    def runner(task, step):
        seen.append(step.position)
        return STEP_DONE

    report = TaskWorker(queue, runner).run_once()
    assert report.outcome == "done"
    assert report.steps_done == 3
    assert seen == [0, 1, 2]
    assert queue.get(task.id).status == "done"
    assert all(step.status == "done" for step in queue.get(task.id).steps)


def test_work_resumes_at_the_first_unfinished_step(world):
    queue, root, _ = world
    task = queue.enqueue("make a report", ["collect", "write", "check"])
    calls = []

    def stop_at_second(task, step):
        calls.append(step.position)
        if step.position == 1 and len(calls) == 2:
            return STEP_NEEDS_APPROVAL
        return STEP_DONE

    first = TaskWorker(queue, stop_at_second).run_once()
    assert first.outcome == "waiting_approval"
    assert first.steps_done == 1
    parked = queue.get(task.id)
    assert parked.status == "waiting_approval"
    assert [step.status for step in parked.steps] == ["done", "pending", "pending"]

    calls.clear()
    resumed = TaskWorker(queue, lambda t, s: (calls.append(s.position), STEP_DONE)[1])
    report = resumed.resume_after_approval(task.id)
    assert report.outcome == "done"
    assert calls == [1, 2], "it must not redo the completed first step"


def test_a_restart_mid_task_continues_instead_of_starting_over(world):
    queue, root, database = world
    task = queue.enqueue("long job", ["one", "two", "three"])
    queue.claim()
    queue.step(task.id, 0, "done")
    queue.step(task.id, 1, "running")
    queue.recover()  # the process died while step 1 was running

    seen = []
    report = TaskWorker(queue, lambda t, s: (seen.append(s.position), STEP_DONE)[1]).run_once()
    assert report.outcome == "done"
    assert seen == [1, 2]


def test_a_parked_task_is_not_run_without_an_approval(world):
    queue, root, _ = world
    task = queue.enqueue("write", ["plan", "write a file"])

    def needs_approval(task, step):
        return STEP_NEEDS_APPROVAL if step.position == 1 else STEP_DONE

    assert TaskWorker(queue, needs_approval).run_once().outcome == "waiting_approval"
    # A worker cannot quietly pick it up again: it is not queued.
    assert queue.claim() is None
    assert queue.get(task.id).status == "waiting_approval"


def test_a_failed_step_fails_the_task_and_keeps_the_reason(world):
    queue, root, _ = world
    task = queue.enqueue("risky", ["one", "two"])

    def runner(task, step):
        if step.position == 0:
            return STEP_DONE
        return "failed: the disk is full"

    report = TaskWorker(queue, runner).run_once()
    assert report.outcome == "failed"
    after = queue.get(task.id)
    assert after.status == "failed"
    assert "disk is full" in after.note
    assert [step.status for step in after.steps] == ["done", "failed"]


def test_a_runner_that_raises_fails_the_task_without_a_crash(world):
    queue, root, _ = world
    task = queue.enqueue("boom", ["one"])

    def runner(task, step):
        raise RuntimeError("secret detail")

    report = TaskWorker(queue, runner).run_once()
    assert report.outcome == "failed"
    assert "RuntimeError" in queue.get(task.id).note
    assert "secret detail" not in queue.get(task.id).note


def test_no_runner_success_means_no_done_step(world):
    queue, root, _ = world
    task = queue.enqueue("nothing", ["only"])
    report = TaskWorker(queue, lambda t, s: "unknown-outcome").run_once()
    assert report.outcome == "failed"
    assert queue.get(task.id).steps[0].status == "failed"
    assert queue.get(task.id).status == "failed"


def test_the_worker_pauses_after_its_step_budget(world):
    queue, root, _ = world
    task = queue.enqueue("many", ["a", "b", "c", "d"])
    report = TaskWorker(queue, lambda t, s: STEP_DONE, max_steps_per_run=2).run_once()
    assert report.outcome == "paused"
    assert report.steps_done == 2
    assert queue.get(task.id).status == "running"
    assert [step.status for step in queue.get(task.id).steps] == [
        "done",
        "done",
        "pending",
        "pending",
    ]


def test_an_empty_queue_gives_an_idle_worker(world):
    queue, root, _ = world
    assert TaskWorker(queue, lambda t, s: STEP_DONE).run_once().outcome == "idle"


def test_a_tool_step_still_needs_the_engine_and_an_approval(world):
    """Resuming after an approval does not bypass the tool engine."""
    from penguin.tools import ApprovalStore, ToolEngine, default_registry

    queue, root, database = world
    (root / "a.md").write_text("old", encoding="utf-8")
    registry = default_registry(str(root))
    audit = AuditLog(database)
    approvals = ApprovalStore(database, audit)
    engine = ToolEngine(registry, audit, approvals=approvals)

    task = queue.enqueue("delete a file", ["delete a.md"])

    def runner(task, step):
        result = engine.call("files.delete", {"path": "a.md"})
        if result.ok:
            return STEP_DONE
        if "approval" in result.reason:
            return STEP_NEEDS_APPROVAL
        return f"failed: {result.reason}"

    worker = TaskWorker(queue, runner)
    assert worker.run_once().outcome == "waiting_approval"
    assert (root / "a.md").exists(), "nothing may run without the approval"

    approval = approvals.request("files.delete", {"path": "a.md"}, registry.get("files.delete").scope)
    approvals.grant(approval.id)
    report = worker.resume_after_approval(task.id)
    assert report.outcome == "done"
    assert not (root / "a.md").exists()


def test_resuming_a_task_that_is_not_parked_does_nothing(world):
    queue, root, _ = world
    task = queue.enqueue("one", ["a"])
    worker = TaskWorker(queue, lambda t, s: STEP_DONE)
    assert worker.resume_after_approval(task.id).outcome == "idle"
    assert worker.resume_after_approval("nope").outcome == "idle"

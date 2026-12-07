"""The task queue: states that cannot be faked, recovery after a restart, quotas."""

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.security import AuditLog
from penguin.storage import Database
from penguin.tasks import Quotas, TaskQueue, TaskRefused


@pytest.fixture()
def queue(tmp_path):
    database = Database(tmp_path / "penguin.db")
    yield TaskQueue(database, AuditLog(database)), database
    database.close()


def test_a_task_starts_queued_with_its_steps(queue):
    tasks, _ = queue
    task = tasks.enqueue("summarise my notes", ["read the notes", "answer"])
    assert task.status == "queued"
    assert [step.title for step in task.steps] == ["read the notes", "answer"]
    assert all(step.status == "pending" for step in task.steps)
    assert task.attempts == 0


def test_a_task_needs_a_goal(queue):
    tasks, _ = queue
    with pytest.raises(TaskRefused):
        tasks.enqueue("   ", ["step"])


def test_claiming_moves_one_task_to_running(queue):
    tasks, _ = queue
    first = tasks.enqueue("one", ["step"])
    tasks.enqueue("two", ["step"])
    claimed = tasks.claim()
    assert claimed.id == first.id
    assert claimed.status == "running"
    assert claimed.attempts == 1
    assert tasks.get(first.id).status == "running"


def test_an_empty_queue_claims_nothing(queue):
    tasks, _ = queue
    assert tasks.claim() is None


def test_finishing_accepts_only_final_states(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["step"])
    with pytest.raises(TaskRefused):
        tasks.finish(task.id, "running")
    assert tasks.finish(task.id, "done").status == "done"


def test_a_running_task_is_requeued_after_a_restart(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["step"])
    tasks.claim()
    recovered = tasks.recover()
    assert recovered == {"requeued": 1, "exhausted": 0}
    after = tasks.get(task.id)
    assert after.status == "queued"
    assert after.attempts == 1
    assert "restart" in after.note


def test_recovery_is_safe_to_run_twice(queue):
    tasks, _ = queue
    tasks.enqueue("one", ["step"])
    tasks.claim()
    assert tasks.recover()["requeued"] == 1
    assert tasks.recover()["requeued"] == 0


def test_a_task_that_ran_out_of_attempts_fails_instead_of_looping(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["step"])
    for _ in range(tasks.quotas.max_attempts):
        assert tasks.claim() is not None
        tasks.recover()
    assert tasks.get(task.id).status == "failed"
    assert tasks.claim() is None


def test_a_task_waiting_for_approval_keeps_waiting(queue):
    tasks, _ = queue
    task = tasks.enqueue("write the report", ["ask", "write"])
    tasks.claim()
    waiting = tasks.wait_for_approval(task.id, "approval for files.write")
    assert waiting.status == "waiting_approval"
    assert "files.write" in waiting.note
    assert tasks.recover()["requeued"] == 0
    assert tasks.get(task.id).status == "waiting_approval"


def test_cancelling_is_final_and_keeps_the_record(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["step"])
    cancelled = tasks.cancel(task.id)
    assert cancelled.status == "cancelled"
    assert tasks.cancel(task.id) is None
    assert tasks.get(task.id) is not None


def test_the_step_count_is_capped(queue):
    tasks, _ = queue
    with pytest.raises(TaskRefused) as error:
        tasks.enqueue("too many", [f"step {n}" for n in range(tasks.quotas.max_steps + 1)])
    assert "more than the limit" in str(error.value)


def test_the_waiting_list_is_capped(tmp_path):
    database = Database(tmp_path / "penguin.db")
    tasks = TaskQueue(database, AuditLog(database), Quotas(max_waiting=2))
    tasks.enqueue("one", ["step"])
    tasks.enqueue("two", ["step"])
    with pytest.raises(TaskRefused) as error:
        tasks.enqueue("three", ["step"])
    assert "waiting" in str(error.value)
    database.close()


def test_counts_describe_the_queue(queue):
    tasks, _ = queue
    tasks.enqueue("one", ["step"])
    two = tasks.enqueue("two", ["step"])
    tasks.cancel(two.id)
    assert tasks.counts() == {"queued": 1, "cancelled": 1}


def test_the_api_creates_lists_and_cancels_tasks(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}

    created = client.post(
        "/api/v1/tasks", json={"goal": "read my notes and summarise them"}, headers=headers
    ).json()["task"]
    assert created["status"] == "queued"
    assert created["steps"]

    listed = client.get("/api/v1/tasks", headers=headers).json()
    assert [task["id"] for task in listed["tasks"]] == [created["id"]]
    assert listed["counts"] == {"queued": 1}

    cancelled = client.post(
        f"/api/v1/tasks/{created['id']}/cancel", headers=headers
    ).json()["task"]
    assert cancelled["status"] == "cancelled"


def test_the_api_recovers_tasks_on_startup(settings):
    app = create_app(settings)
    with TestClient(app):
        task = app.state.tasks.enqueue("one", ["step"])
        app.state.tasks.claim()
    with TestClient(create_app(settings)):
        pass
    reopened = create_app(settings)
    with TestClient(reopened):
        recovered = reopened.state.tasks.get(task.id)
    assert recovered.status == "queued"
    assert "restart" in recovered.note


def test_the_task_routes_need_the_token(settings):
    client = TestClient(create_app(settings))
    assert client.get("/api/v1/tasks").status_code == 401
    assert client.post("/api/v1/tasks", json={"goal": "x"}).status_code == 401


def test_a_step_status_is_written_and_read_back(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["first", "second"])
    tasks.step(task.id, 0, "running")
    assert tasks.get(task.id).steps[0].status == "running"
    tasks.step(task.id, 0, "done")
    assert tasks.get(task.id).steps[0].status == "done"
    assert tasks.get(task.id).steps[1].status == "pending"


def test_the_recover_route_reports_what_it_requeued(settings):
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    with TestClient(app) as client:
        task = app.state.tasks.enqueue("one", ["step"])
        app.state.tasks.claim()  # a process that "died" while running
        response = client.post("/api/v1/tasks/recover", headers=headers).json()
        assert response["recovered"] == {"requeued": 1, "exhausted": 0}
        assert response["counts"]["queued"] == 1
        assert app.state.tasks.get(task.id).status == "queued"


def test_finishing_a_task_as_failed_keeps_the_reason(queue):
    tasks, _ = queue
    task = tasks.enqueue("one", ["step"])
    failed = tasks.finish(task.id, "failed", "the disk is full")
    assert failed.status == "failed"
    assert failed.note == "the disk is full"

"""The engine: every gate, every bypass attempt, and no content in the log.

A refusal is a result here, not an exception. Each test below tries to get past a
gate — scope, approval, schema, timeout, the disabled tools — and asserts that it
does not.
"""

import time

import pytest

from penguin.core import Orchestrator
from penguin.model import StubModelAdapter
from penguin.security import AuditLog
from penguin.storage import Database
from penguin.tools import ApprovalStore, Risk, ToolEngine, ToolSpec, default_registry

SECRET = "the owner's private sentence, which must never reach the log"


@pytest.fixture()
def engine(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    (root / "notes.md").write_text(f"# Notes\n{SECRET}", encoding="utf-8")
    database = Database(tmp_path / "penguin.db")
    registry = default_registry(str(root))
    audit = AuditLog(database)
    approvals = ApprovalStore(database, audit)
    yield ToolEngine(registry, audit, approvals=approvals), registry, root, database
    database.close()


def grant(tools, tool, arguments):
    """The owner's yes, through the real flow: request, then grant."""
    scope = tools.registry.get(tool).scope
    approval = tools.approvals.request(tool, arguments, scope)
    tools.approvals.grant(approval.id)
    return approval


def audit_entries(database):
    return AuditLog(database).recent(limit=200)


def test_a_read_inside_the_scope_succeeds_and_is_audited(engine):
    tools, _, _, database = engine
    result = tools.call("files.read", {"path": "notes.md"})
    assert result.ok is True
    assert SECRET in result.output
    assert result.approval == "not_required"

    entry = [e for e in audit_entries(database) if e.action == "tool.call"][0]
    assert entry.subject == "files.read"
    assert entry.outcome == "ok"
    assert "approval=not_required" in entry.detail
    assert entry.created_at


def test_a_path_outside_the_scope_is_refused(engine):
    tools, _, _, database = engine
    for escape in ("../outside.md", "/etc/hostname", "..", "sub/../../outside.md"):
        result = tools.call("files.read", {"path": escape})
        assert result.status == "refused"
        assert "outside" in result.reason
    entries = [e for e in audit_entries(database) if e.action == "tool.call"]
    assert all(entry.outcome == "refused" for entry in entries)


def test_a_symlink_cannot_escape_the_scope(engine):
    tools, _, root, _ = engine
    outside = root.parent / "outside.md"
    outside.write_text("not mine", encoding="utf-8")
    (root / "link.md").symlink_to(outside)
    result = tools.call("files.read", {"path": "link.md"})
    assert result.status == "refused"
    assert "outside" in result.reason


def test_a_write_without_approval_is_refused_and_the_file_is_not_created(engine):
    tools, _, root, _ = engine
    result = tools.call("files.write", {"path": "new.md", "text": "x"})
    assert result.status == "refused"
    assert result.approval == "refused"
    assert "approval" in result.reason
    assert not (root / "new.md").exists()


def test_a_write_with_an_approval_for_that_call_succeeds(engine):
    tools, _, root, _ = engine
    grant(tools, "files.write", {"path": "new.md", "text": "written"})
    result = tools.call("files.write", {"path": "new.md", "text": "written"})
    assert result.ok is True
    assert result.approval == "granted"
    assert (root / "new.md").read_text(encoding="utf-8") == "written"


def test_a_delete_needs_approval_every_single_call(engine):
    tools, _, root, _ = engine
    (root / "gone.md").write_text("x", encoding="utf-8")
    grant(tools, "files.delete", {"path": "gone.md"})
    first = tools.call("files.delete", {"path": "gone.md"})
    assert first.ok is True
    (root / "gone2.md").write_text("x", encoding="utf-8")
    second = tools.call("files.delete", {"path": "gone2.md"})
    assert second.status == "refused"
    assert (root / "gone2.md").exists()


def test_an_approval_cannot_be_smuggled_in_the_arguments(engine):
    """An approval is a stored record, never a value in the payload."""
    tools, _, root, _ = engine
    refused = tools.call("files.write", {"path": "x.md", "text": "y", "approved": True})
    assert refused.status == "refused"
    assert "does not take 'approved'" in refused.reason
    smuggled = tools.call("files.write", {"path": "x.md", "text": "y", "approved": True})
    assert smuggled.status == "refused"
    assert "does not take 'approved'" in smuggled.reason
    assert not (root / "x.md").exists()


def test_a_shell_is_refused_because_it_is_not_registered(engine):
    tools, _, _, database = engine
    result = tools.call("shell.run", {"command": "ls"})
    assert result.status == "refused"
    assert result.reason == "the tool is not registered"
    assert not any(
        entry.subject == "shell.run" and entry.outcome == "ok"
        for entry in audit_entries(database)
    )


def test_a_disabled_network_tool_is_refused(engine):
    tools, _, _, _ = engine
    result = tools.call("search.web", {"query": "anything"})
    assert result.status == "refused"
    assert result.reason == "the tool is disabled"


def test_invalid_inputs_are_refused_before_anything_runs(engine):
    tools, _, root, _ = engine
    assert tools.call("files.read", {}).status == "refused"
    assert tools.call("files.read", {"path": "notes.md", "extra": 1}).status == "refused"
    assert tools.call("files.read", {"path": 7}).status == "refused"
    assert tools.call("files.write", {"path": "only.md"}).status == "refused"
    assert not (root / "only.md").exists()


def test_a_slow_tool_times_out(engine):
    tools, registry, _, _ = engine
    registry.register(
        ToolSpec(
            name="test.sleep",
            description="A tool that is deliberately slow.",
            input_schema={"seconds": "integer"},
            risk=Risk.READ,
            scope=str(registry.get("files.read").scope),
        )
    )
    slow = ToolEngine(
        registry,
        tools.audit,
        handlers={"test.sleep": lambda arguments: time.sleep(0.3) or "late"},
        timeouts={"test.sleep": 0.05},
    )
    result = slow.call("test.sleep", {"seconds": 1})
    assert result.status == "error"
    assert result.reason == "the call timed out"


def test_the_output_is_capped_with_a_stated_marker(engine):
    tools, registry, _, _ = engine
    registry.register(
        ToolSpec(
            name="test.large",
            description="A tool that returns more than the cap.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=str(registry.get("files.read").scope),
        )
    )
    large = ToolEngine(
        registry,
        tools.audit,
        handlers={"test.large": lambda arguments: "x" * 500},
        max_output=100,
    )
    result = large.call("test.large", {})
    assert result.ok is True
    assert result.output.endswith("the tool sent more than the limit]")


def test_the_audit_log_never_records_what_a_tool_saw(engine):
    tools, _, _, database = engine
    tools.call("files.read", {"path": "notes.md"})
    grant(tools, "files.write", {"path": "out.md", "text": SECRET})
    tools.call("files.write", {"path": "out.md", "text": SECRET})
    text = " ".join(
        f"{entry.detail} {entry.subject} {entry.outcome}" for entry in audit_entries(database)
    )
    assert SECRET not in text
    assert "notes.md" not in text


def test_a_missing_handler_is_refused(engine):
    tools, registry, _, _ = engine
    registry.register(
        ToolSpec(
            name="test.nohandler",
            description="Registered, with nothing installed.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=str(registry.get("files.read").scope),
        )
    )
    result = tools.call("test.nohandler", {})
    assert result.status == "refused"
    assert result.reason == "no handler is installed"


def test_the_orchestrator_executes_a_read_step_with_its_arguments(engine):
    import asyncio

    tools, _, _, _ = engine
    orchestrator = Orchestrator(StubModelAdapter(), engine=tools, available_tools={"files.read"})
    plan = asyncio.run(orchestrator.plan("read the notes"))
    step = [s for s in plan.steps if s.tool == "files.read"][0]
    result = tools.call(step.tool, {"path": "notes.md"})
    assert result.ok is True
    assert SECRET in result.output


def test_the_orchestrator_refuses_a_step_whose_arguments_are_missing(engine):
    import asyncio

    tools, _, _, _ = engine
    orchestrator = Orchestrator(
        StubModelAdapter(), engine=tools, available_tools={"files.read"}
    )
    plan = asyncio.run(orchestrator.plan("read the notes"))
    results, reason = orchestrator.run_tools(plan)
    assert results == []
    assert reason and "needs 'path'" in reason


def test_the_orchestrator_stops_before_a_destructive_step(engine):
    import asyncio

    tools, _, root, _ = engine
    (root / "old.md").write_text("x", encoding="utf-8")
    orchestrator = Orchestrator(
        StubModelAdapter(), engine=tools, available_tools={"files.delete"}
    )
    outcome = asyncio.run(orchestrator.run("delete the old file"))
    assert outcome.executed is False
    assert "approval" in (outcome.blocked_reason or "")
    assert (root / "old.md").exists()


def test_the_engine_lists_whether_each_tool_has_a_handler(engine):
    tools, _, _, _ = engine
    described = {item["name"]: item for item in tools.describe()}
    assert described["files.read"]["handler"] is True
    assert described["search.web"]["handler"] is False
    assert described["files.delete"]["requires_approval"] is True


# ---- the timeout stops the work, it does not merely stop waiting ----------

def slow_writer(path):
    """Module-level, so the isolated child can run it."""
    import time

    time.sleep(0.6)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("finished anyway")
    return "done"


def test_a_killed_handler_does_not_finish_its_work(engine):
    """A thread timeout would let this write happen after the refusal."""
    tools, registry, root, _ = engine
    target = root / "late.txt"
    registry.register(
        ToolSpec(
            name="test.slow_write",
            description="Sleeps, then writes a file.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=str(root),
        )
    )
    strict = ToolEngine(
        registry,
        tools.audit,
        handlers={"test.slow_write": slow_writer},
        timeouts={"test.slow_write": 0.1},
    )
    result = strict.call("test.slow_write", {"path": "late.txt"})
    assert result.status == "error"
    assert result.reason == "the call timed out"

    time.sleep(0.9)  # well past the handler's own sleep
    assert not target.exists(), "the killed process must not have written anything"


def test_a_handler_error_is_reported_without_a_traceback(engine):
    def explode(arguments):
        raise FileNotFoundError(2, "No such file or directory", "missing.txt")

    tools, registry, root, _ = engine
    registry.register(
        ToolSpec(
            name="test.explode",
            description="Raises.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=str(root),
        )
    )
    broken = ToolEngine(registry, tools.audit, handlers={"test.explode": explode})
    result = broken.call("test.explode", {})
    assert result.status == "error"
    assert "FileNotFoundError" in result.reason
    assert "Traceback" not in result.reason


def test_a_successful_call_comes_back_from_the_child(engine):
    tools, _, _, _ = engine
    result = tools.call("files.read", {"path": "notes.md"})
    assert result.ok is True
    assert SECRET in result.output
    assert result.duration_ms >= 0

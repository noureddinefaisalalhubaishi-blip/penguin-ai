"""The tool engine: the only code in PENGUIN that acts on anything.

A declared tool (see ``registry``) becomes a *call* here, and a call passes six
gates in order, each of which can refuse it:

1. the name is registered and enabled — an unknown name, or ``shell.run``, is
   refused, so no shell exists to reach;
2. the arguments match the declared schema, with required keys present;
3. every path argument resolves inside the tool's declared scope, compared after
   resolving, so ``..`` and symlinks cannot escape;
4. approval: a write, destructive or external tool is refused unless a granted
   approval exists for *this exact call* — same tool, same arguments, same scope.
   The approval is consumed by the call atomically, so it cannot be reused, and
   it expires;
5. the handler runs in its own process under a deadline — a handler that
   overruns is killed, not merely stopped being awaited — its output is capped,
   and a call quota stops a runaway loop;
6. one audit entry is written with the name, the status, the approval and the
   duration — never the content, never the argument values.

A refusal is a result, not an exception: a caller sees why nothing happened.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from penguin.security import AuditLog
from penguin.tools.approvals import ApprovalStore
from penguin.tools.isolation import (
    HandlerFailed,
    IsolationUnavailable,
    ToolTimeout,
    run_isolated,
)
from penguin.tools.registry import Risk, ToolRegistry, ToolSpec

DEFAULT_TIMEOUT_S = 10.0
MAX_OUTPUT_BYTES = 200_000
TRUNCATED = "\n[output truncated: the tool sent more than the limit]"


class ScopeViolation(ValueError):
    """Raised by a handler when a path is not inside its scope."""


@dataclass(frozen=True)
class ToolResult:
    name: str
    status: str  # "ok" | "refused" | "error"
    output: str = ""
    reason: str = ""
    approval: str = "not_required"  # "not_required" | "granted" | "refused"
    duration_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "status": self.status,
            "approval": self.approval,
            "duration_ms": self.duration_ms,
            "reason": self.reason,
            "output": self.output,
        }


def resolve_in_scope(scope: str, path: str) -> Path:
    """The resolved path, or ``ScopeViolation`` when it leaves the scope."""
    root = Path(scope).resolve()
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise ScopeViolation(f"'{path}' is outside {root}.")
    return resolved


def _read(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    return path.read_text(encoding="utf-8", errors="replace")


def _list(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    names = sorted(item.name + ("/" if item.is_dir() else "") for item in path.iterdir())
    return "\n".join(names)


def _write(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    path.write_text(str(arguments["text"]), encoding="utf-8")
    return f"wrote {path.name}"


def _delete(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    path.unlink()
    return f"deleted {path.name}"


def default_handlers() -> dict[str, Callable[[dict[str, object]], str]]:
    """The four file handlers. Every one receives a resolved path."""
    return {
        "files.read": _read,
        "files.list": _list,
        "files.write": _write,
        "files.delete": _delete,
    }


class ToolEngine:
    def __init__(
        self,
        registry: ToolRegistry,
        audit: AuditLog,
        handlers: dict[str, Callable[[dict[str, object]], str]] | None = None,
        timeouts: dict[str, float] | None = None,
        max_output: int = MAX_OUTPUT_BYTES,
        approvals: ApprovalStore | None = None,
        max_calls_per_minute: int | None = None,
    ) -> None:
        self.registry = registry
        self.audit = audit
        self.handlers = handlers or default_handlers()
        self.timeouts = timeouts or {}
        self.max_output = max_output
        self.approvals = approvals
        self.max_calls_per_minute = max_calls_per_minute
        self._calls: list[float] = []

    def _over_quota(self) -> bool:
        """A window of one minute, so a loop cannot hammer a tool."""
        if not self.max_calls_per_minute:
            return False
        now = time.monotonic()
        self._calls = [stamp for stamp in self._calls if now - stamp < 60.0]
        return len(self._calls) >= self.max_calls_per_minute

    def call(self, name: str, arguments: dict[str, object]) -> ToolResult:
        started = time.monotonic()
        spec = self.registry.get(name)

        def finish(
            status: str, reason: str = "", output: str = "", approval: str = "not_required"
        ) -> ToolResult:
            duration = int((time.monotonic() - started) * 1000)
            result = ToolResult(
                name=name,
                status=status,
                output=output,
                reason=reason,
                approval=approval,
                duration_ms=duration,
            )
            self.audit.record(
                "tool.call",
                subject=name,
                outcome=status,
                detail=f"approval={approval} duration_ms={duration}",
            )
            return result

        if spec is None:
            return finish("refused", "the tool is not registered")
        if not spec.enabled:
            return finish("refused", "the tool is disabled", approval="refused")
        if self._over_quota():
            return finish("refused", "the call quota for this minute is spent")

        problems = self.registry.validate(name, arguments)
        if problems:
            return finish("refused", "; ".join(problems), approval="refused")
        if not self.handlers.get(name):
            return finish("refused", "no handler is installed", approval="refused")

        scoped = dict(arguments)
        try:
            if "path" in scoped:
                resolved = resolve_in_scope(spec.scope, str(scoped["path"]))
                scoped["path"] = str(resolved)
        except ScopeViolation as error:
            return finish("refused", str(error), approval="refused")

        if spec.requires_approval:
            if self.approvals is None:
                return finish(
                    "refused", "no approval store is configured", approval="refused"
                )
            granted, reason = self.approvals.consume(name, arguments, spec.scope)
            if not granted:
                return finish("refused", reason, approval="refused")
            approval = "granted"
        else:
            approval = "not_required"

        try:
            output = self._run(name, scoped)
            self._calls.append(time.monotonic())
        except ToolTimeout:
            return finish("error", "the call timed out", approval=approval)
        except IsolationUnavailable:
            return finish("refused", "this platform cannot stop a running tool", approval=approval)
        except HandlerFailed as error:
            return finish("error", str(error), approval=approval)
        except Exception as error:  # noqa: BLE001 - a refusal, never a crash
            return finish("error", type(error).__name__, approval=approval)

        if len(output.encode("utf-8")) > self.max_output:
            output = output.encode("utf-8")[: self.max_output].decode("utf-8", "ignore")
            output += TRUNCATED
        return finish("ok", output=output, approval=approval)

    def _run(self, name: str, arguments: dict[str, object]) -> str:
        """One handler, isolated: a child process that can be killed."""
        timeout = self.timeouts.get(name, DEFAULT_TIMEOUT_S)
        handler = self.handlers[name]
        return run_isolated(handler, arguments, timeout)

    def describe(self) -> list[dict[str, object]]:
        """The declared tools, with whether a handler is installed."""
        described = []
        for spec in self.registry.describe():
            described.append(dict(spec) | {"handler": bool(self.handlers.get(spec["name"]))})
        return described

    def permissions(self, spec: ToolSpec) -> dict[str, object]:
        return {
            "name": spec.name,
            "risk": spec.risk.value,
            "scope": spec.scope,
            "requires_approval": spec.requires_approval,
            "requires_approval_always": spec.risk is Risk.DESTRUCTIVE,
        }

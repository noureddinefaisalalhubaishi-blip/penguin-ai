"""The local API. Versioned, authenticated, loopback by default.

Health proves the process, the database and the token path; chat answers through
the orchestrator and streams its plan, its tools and its sources; knowledge
imports, searches, reindexes and deletes the owner's own files; tools are
declared with their permissions and executed only through the engine, after an
approval bound to one exact call that only the owner's local key can grant; tasks
are queued, recovered and cancelled; and custody routes give the owner their
data: privacy summary, audit trail, export, deletion and a gated erase.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from penguin import __version__
from penguin.config import Settings, get_settings
from penguin.core import Orchestrator
from penguin.knowledge import KnowledgeLibrary
from penguin.knowledge.library import OutsideTheLibrary
from penguin.knowledge.pdf import UnsupportedPdf
from penguin.memory import ConversationRepository
from penguin.model import ChatMessage, build_adapter, probe_hardware
from penguin.model.adapter import endpoint_report
from penguin.runtime.factory import build_model, selection_report
from penguin.observability import configure_logging, get_logger
from penguin.planning import build_plan
from penguin.privacy import DataCustodian, EraseRequiresConfirmation
from penguin.privacy.data import ERASE_CONFIRMATION
from penguin.reasoning import verify_plan
from penguin.security import AuditLog, OwnerPresence
from penguin.security.presence import HEADER as OWNER_HEADER
from penguin.storage import Database
from penguin.tasks import Quotas, TaskQueue, TaskRefused
from penguin.tools import ApprovalStore, ToolEngine, default_registry
from penguin.tools.approvals import DEFAULT_TTL_SECONDS, ApprovalRefused

logger = get_logger("penguin.api")


class NewConversation(BaseModel):
    title: str = Field(default="", max_length=200)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=32000)
    conversation_id: str | None = None


class EraseRequest(BaseModel):
    confirmation: str = Field(min_length=1, max_length=64)


class ImportRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class ToolCallRequest(BaseModel):
    tool: str = Field(min_length=1, max_length=100)
    arguments: dict[str, object] = Field(default_factory=dict)


class TaskRequest(BaseModel):
    goal: str = Field(min_length=1, max_length=4000)


def _sse(payload: dict[str, object]) -> bytes:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_directories()
    configure_logging(settings.log_level)

    database = Database(settings.db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # A task that was running when the last process stopped goes back in the
        # queue; a running task is never left pretending to be alive.
        recovered = app.state.tasks.recover()
        logger.info("penguin api started", extra={"event": "startup"})
        if recovered["requeued"] or recovered["exhausted"]:
            logger.info("tasks recovered", extra={"event": "task_recover"})
        try:
            yield
        finally:
            database.close()
            logger.info("penguin api stopped", extra={"event": "shutdown"})

    app = FastAPI(
        title="PENGUIN AI",
        version=__version__,
        description="Independent local-first personal AI platform. Local API.",
        lifespan=lifespan,
    )
    conversations = ConversationRepository(database)
    adapter = build_model()
    registry = default_registry(str(settings.docs_path))
    audit = AuditLog(database)
    custodian = DataCustodian(database, audit)
    library = KnowledgeLibrary(database, settings.docs_path, audit)
    presence = OwnerPresence(settings.home)
    presence.ensure()
    approvals = ApprovalStore(database, audit, ttl_seconds=DEFAULT_TTL_SECONDS)
    engine = ToolEngine(registry, audit, approvals=approvals, max_calls_per_minute=60)
    tasks = TaskQueue(database, audit, Quotas())
    # The orchestrator reads the owner's own documents and runs only the tool
    # steps the engine allows, so a retrieved fact and a real action stay apart.
    orchestrator = Orchestrator(
        adapter,
        available_tools=registry.enabled(),
        library=library,
        engine=engine,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.conversations = conversations
    app.state.adapter = adapter
    app.state.orchestrator = orchestrator
    app.state.audit = audit
    app.state.custodian = custodian
    app.state.library = library
    app.state.registry = registry
    app.state.engine = engine
    app.state.approvals = approvals
    app.state.presence = presence
    app.state.tasks = tasks

    def require_token(request: Request) -> None:
        """Every non-health route needs the bearer token.

        Compared in constant time. The token is never logged, and a wrong one is
        answered without telling the caller whether it was close.
        """
        header = request.headers.get("authorization", "")
        scheme, _, presented = header.partition(" ")
        expected = request.app.state.settings.api_token()
        if scheme.lower() != "bearer" or not hmac.compare_digest(presented, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid API token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    def require_owner(request: Request) -> None:
        """Granting an approval needs the owner's local key, not just the token.

        The key is a file in the owner's own home with 0600 permissions, so this
        proves presence at the machine — and nothing more than that.
        """
        presented = request.headers.get(OWNER_HEADER)
        if not request.app.state.presence.verify(presented):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Granting an approval needs the owner's local key in the "
                    f"'{OWNER_HEADER}' header."
                ),
            )

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.detail},
            headers=exc.headers or {},
        )

    @app.get("/api/v1/health")
    def health() -> dict[str, object]:
        """Liveness without secrets: no token, no paths, no configuration."""
        return {
            "status": "ok",
            "service": "penguin-ai",
            "version": __version__,
            "time": _now(),
        }

    @app.get("/api/v1/settings", dependencies=[Depends(require_token)])
    def read_settings() -> dict[str, object]:
        view = app.state.settings.public_view()
        view["database_health"] = database.health()
        return view

    @app.post("/api/v1/conversations", dependencies=[Depends(require_token)], status_code=201)
    def create_conversation(body: NewConversation) -> dict[str, str]:
        return {"id": conversations.create(body.title)}

    @app.get("/api/v1/conversations", dependencies=[Depends(require_token)])
    def list_conversations() -> dict[str, object]:
        return {"conversations": conversations.list()}

    @app.get("/api/v1/conversations/{conversation_id}", dependencies=[Depends(require_token)])
    def read_conversation(conversation_id: str) -> dict[str, object]:
        if not conversations.exists(conversation_id):
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return {
            "id": conversation_id,
            "messages": [
                {"role": m.role, "content": m.content, "created_at": m.created_at}
                for m in conversations.messages(conversation_id)
            ],
        }

    @app.get("/api/v1/models", dependencies=[Depends(require_token)])
    async def models() -> dict[str, object]:
        return {
            "adapter": await adapter.health(),
            "endpoint": endpoint_report(),
            "hardware": probe_hardware().as_dict(),
            "runtime": selection_report(),
        }

    @app.post("/api/v1/plan", dependencies=[Depends(require_token)])
    async def plan_request(body: ChatRequest) -> dict[str, object]:
        """The plan this request would produce, and whether it can run yet.

        Useful on its own: it shows what the system understood before anything
        is spent on generation, and it names the tool a step is waiting for.
        """
        plan = await orchestrator.plan(body.message)
        check = verify_plan(plan, orchestrator.available_tools)
        reason = orchestrator.blocked_reason(plan, check)
        return {
            "plan": plan.as_dict(),
            "verification": check.as_dict(),
            "runnable": reason is None,
            "blocked_reason": reason,
        }

    @app.post("/api/v1/chat", dependencies=[Depends(require_token)])
    def chat(body: ChatRequest) -> StreamingResponse:
        """One turn, streamed as server-sent events, produced by the orchestrator.

        The user's message is stored before generation starts, so an interrupted
        stream never loses what was asked. The plan and the retrieved sources are
        streamed before any generation, a plan that cannot run is refused with
        its reason, and the answer is verified before it is stored.
        """
        if not body.message.strip():
            raise HTTPException(status_code=422, detail="The message is empty.")

        conversation_id = body.conversation_id
        if conversation_id is None:
            conversation_id = conversations.create(title=body.message[:60])
        elif not conversations.exists(conversation_id):
            raise HTTPException(status_code=404, detail="Conversation not found.")

        conversations.append(conversation_id, "user", body.message)
        audit.record("chat.turn", subject=conversation_id, detail=f"adapter={adapter.name}")
        history = [
            ChatMessage(m.role, m.content) for m in conversations.messages(conversation_id)
        ]

        async def events() -> AsyncIterator[bytes]:
            collected: list[str] = []
            try:
                yield _sse({"event": "start", "conversation_id": conversation_id})
                async for event in orchestrator.stream(body.message, history):
                    kind = event.get("event")
                    if kind == "plan":
                        yield _sse(
                            {
                                "event": "plan",
                                "plan": event["plan"],
                                "verification": event["verification"],
                            }
                        )
                    elif kind == "tool":
                        yield _sse({"event": "tool", "results": event["results"]})
                    elif kind == "sources":
                        found = event["sources"]
                        if found:
                            audit.record(
                                "knowledge.use",
                                subject=conversation_id,
                                detail=f"sources={len(found)}",
                            )
                        yield _sse({"event": "sources", "sources": found})
                    elif kind == "refused":
                        audit.record(
                            "chat.refused", subject=conversation_id, outcome="refused"
                        )
                        yield _sse({"event": "refused", "reason": event["reason"]})
                    elif kind == "token":
                        collected.append(str(event["text"]))
                        yield _sse({"event": "token", "text": event["text"]})
                    elif kind == "verification":
                        yield _sse(
                            {"event": "verification", "verification": event["verification"]}
                        )
            except Exception as error:  # noqa: BLE001 - reported, never a crash
                logger.warning("chat failed", extra={"event": "chat_error"})
                audit.record("chat.turn", subject=conversation_id, outcome="error")
                yield _sse({"event": "error", "error": str(error)[:300]})
            finally:
                if collected:
                    conversations.append(conversation_id, "assistant", "".join(collected))
                yield _sse({"event": "done", "conversation_id": conversation_id})

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"cache-control": "no-store", "x-conversation-id": conversation_id},
        )

    @app.get("/api/v1/tools", dependencies=[Depends(require_token)])
    def list_tools() -> dict[str, object]:
        """What tools exist, what each may touch, and what needs approval."""
        return {
            "tools": engine.describe(),
            "execution": (
                "the engine runs a read tool inside its scope; a write, destructive "
                "or external tool is refused without an approval for that exact call"
            ),
            "approval": {
                "ttl_seconds": DEFAULT_TTL_SECONDS,
                "single_use": True,
                "bound_to": "tool, scope and every argument",
                "grant_requires": "the owner's local key, not only the API token",
                "owner_key_file": str(presence.path),
            },
            "note": "shell.run is not registered at all, and search.web is disabled.",
        }

    @app.post("/api/v1/tools/approvals", dependencies=[Depends(require_token)])
    def request_approval(body: ToolCallRequest) -> dict[str, object]:
        """Ask the owner to approve one exact call. Nothing runs here."""
        spec = registry.get(body.tool)
        if spec is None:
            raise HTTPException(status_code=404, detail="Tool not registered.")
        if not spec.enabled:
            raise HTTPException(status_code=400, detail="That tool is disabled.")
        problems = registry.validate(body.tool, body.arguments)
        if problems:
            raise HTTPException(status_code=422, detail="; ".join(problems))
        if not spec.requires_approval:
            raise HTTPException(
                status_code=400,
                detail="That tool is safe to call without approval; call it directly.",
            )
        try:
            approval = approvals.request(body.tool, body.arguments, spec.scope)
        except ApprovalRefused as error:
            raise HTTPException(status_code=429, detail=str(error)) from error
        return {
            "approval": approval.as_dict(),
            "next": "POST /api/v1/tools/approvals/{id}/approve to grant it, with the owner's key",
            "expires_in_seconds": DEFAULT_TTL_SECONDS,
        }

    @app.post(
        "/api/v1/tools/approvals/{approval_id}/approve",
        dependencies=[Depends(require_token), Depends(require_owner)],
    )
    def grant_approval(approval_id: str) -> dict[str, object]:
        approval = approvals.grant(approval_id)
        if approval is None:
            raise HTTPException(status_code=404, detail="Approval not found.")
        if approval.status != "granted":
            raise HTTPException(
                status_code=409,
                detail=f"That approval is {approval.status} and cannot be granted.",
            )
        return {"approval": approval.as_dict()}

    @app.post(
        "/api/v1/tools/approvals/{approval_id}/cancel",
        dependencies=[Depends(require_token), Depends(require_owner)],
    )
    def cancel_approval(approval_id: str) -> dict[str, object]:
        if not approvals.cancel(approval_id):
            raise HTTPException(
                status_code=409, detail="Only a pending approval can be cancelled."
            )
        return {"cancelled": approval_id}

    @app.get("/api/v1/tools/approvals", dependencies=[Depends(require_token)])
    def list_approvals(limit: int = 50) -> dict[str, object]:
        return {
            "approvals": [approval.as_dict() for approval in approvals.recent(limit)],
            "expired_purged": approvals.purge_expired(),
        }

    @app.post("/api/v1/tools/call", dependencies=[Depends(require_token)])
    def call_tool(body: ToolCallRequest) -> dict[str, object]:
        """Run one declared tool through every gate of the engine."""
        result = engine.call(body.tool, body.arguments)
        return {"result": result.as_dict()}

    @app.post("/api/v1/tasks", dependencies=[Depends(require_token)], status_code=201)
    def create_task(body: TaskRequest) -> dict[str, object]:
        plan = build_plan(body.goal)
        steps = [
            f"{step.title} ({step.tool})" if step.tool else step.title
            for step in plan.steps
        ]
        try:
            task = tasks.enqueue(body.goal, steps)
        except TaskRefused as error:
            raise HTTPException(status_code=429, detail=str(error)) from error
        return {"task": task.as_dict()}

    @app.get("/api/v1/tasks", dependencies=[Depends(require_token)])
    def list_tasks(status_filter: str | None = None, limit: int = 50) -> dict[str, object]:
        found = tasks.list(status_filter, limit)
        return {"tasks": [task.as_dict() for task in found], "counts": tasks.counts()}

    @app.post("/api/v1/tasks/{task_id}/cancel", dependencies=[Depends(require_token)])
    def cancel_task(task_id: str) -> dict[str, object]:
        task = tasks.cancel(task_id)
        if task is None:
            raise HTTPException(
                status_code=409, detail="Task not found, or already finished."
            )
        return {"task": task.as_dict()}

    @app.post("/api/v1/tasks/recover", dependencies=[Depends(require_token)])
    def recover_tasks() -> dict[str, object]:
        return {"recovered": tasks.recover(), "counts": tasks.counts()}

    @app.get("/api/v1/knowledge", dependencies=[Depends(require_token)])
    def list_documents() -> dict[str, object]:
        return {
            "documents": [document.as_dict() for document in library.documents()],
            "root": str(settings.docs_path),
            "note": "The library reads only inside root, and stores text locally.",
        }

    @app.post("/api/v1/knowledge/import", dependencies=[Depends(require_token)])
    def import_document(body: ImportRequest) -> dict[str, object]:
        try:
            document = library.import_file(body.path)
        except (OutsideTheLibrary, UnsupportedPdf) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail=f"Not found: {body.path}") from error
        return {"document": document.as_dict()}

    @app.post("/api/v1/knowledge/ingest", dependencies=[Depends(require_token)])
    def ingest_folder() -> dict[str, object]:
        """Read every supported file inside the documents folder."""
        return library.ingest_folder()

    @app.post("/api/v1/knowledge/reindex", dependencies=[Depends(require_token)])
    def reindex() -> dict[str, object]:
        """Rebuild the index from the files, after changes made outside PENGUIN."""
        return library.reindex()

    @app.get("/api/v1/knowledge/search", dependencies=[Depends(require_token)])
    def search_knowledge(q: str, limit: int = 5) -> dict[str, object]:
        return library.context(q, limit)

    @app.delete("/api/v1/knowledge/{document_id}", dependencies=[Depends(require_token)])
    def delete_document(document_id: str) -> dict[str, object]:
        if not library.delete(document_id):
            raise HTTPException(status_code=404, detail="Document not found.")
        return {"deleted": document_id}

    @app.get("/api/v1/privacy", dependencies=[Depends(require_token)])
    def privacy_summary() -> dict[str, object]:
        """What is stored and where it goes. No personal content in the answer."""
        return {
            "stored": custodian.inventory(),
            "storage": {
                "database": str(settings.db_path),
                "documents": str(settings.docs_path),
                "local_only": True,
            },
            "outbound_network": {
                "model_adapter": adapter.name,
                "endpoint": endpoint_report(),
                "note": (
                    "The only outbound connection is to the model server you configure. "
                    "With the stub adapter nothing leaves the machine, and a host off "
                    "this machine is refused unless you allow it explicitly."
                ),
            },
            "erase_confirmation_phrase": ERASE_CONFIRMATION,
        }

    @app.get("/api/v1/audit", dependencies=[Depends(require_token)])
    def audit_entries(limit: int = 100) -> dict[str, object]:
        return {"entries": [entry.as_dict() for entry in audit.recent(limit)]}

    @app.get("/api/v1/data/export", dependencies=[Depends(require_token)])
    def export_data() -> dict[str, object]:
        return custodian.export()

    @app.delete("/api/v1/conversations/{conversation_id}", dependencies=[Depends(require_token)])
    def delete_conversation(conversation_id: str) -> dict[str, object]:
        removed = custodian.delete_conversation(conversation_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return {"deleted": conversation_id}

    @app.post("/api/v1/data/erase", dependencies=[Depends(require_token)])
    def erase_data(body: EraseRequest) -> dict[str, object]:
        try:
            counts = custodian.erase(body.confirmation)
        except EraseRequiresConfirmation as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"erased": counts}

    @app.get("/api/v1/health/details", dependencies=[Depends(require_token)])
    def health_details() -> dict[str, object]:
        return {
            "status": "ok",
            "database": database.health(),
            "settings": asdict(app.state.settings) | {"home": str(settings.home)},
            "runtime": selection_report(),
        }

    return app


app = None  # created by the CLI, so importing the module has no side effects

"""Assemble the components into one object.

The API module used to build every component inside its own factory. This module
does that assembly once, in one place, and hands the result to the layers as a
:class:`~penguin.dependencies.Dependencies` container. Nothing here changes what
a component does; it only decides what exists and in which order it starts.
"""

from __future__ import annotations

from typing import Any

from core.clock import Clock
from core.events import EventBus
from core.identifiers import Identifiers

from conversations import ConversationRepository
from intelligence.engine import Orchestrator
from knowledge import KnowledgeLibrary
from model import build_adapter
from monitoring import configure_logging
from penguin.config import Settings, get_settings
from penguin.dependencies import Dependencies
from penguin.lifecycle import Lifecycle, LifecycleState, Step
from privacy import DataCustodian
from runtime.factory import build_model
from security.approvals import DEFAULT_TTL_SECONDS, ApprovalStore
from security.audit import AuditLog
from security.owner_confirmation import OwnerPresence
from storage import Database
from tasks import Quotas, TaskQueue
from tools import ToolEngine, default_registry


class Application:
    """The assembled application: components, dependencies and lifecycle."""

    def __init__(
        self,
        settings: Settings,
        dependencies: Dependencies,
        lifecycle: Lifecycle,
        database: Database,
    ):
        if not isinstance(settings, Settings):
            raise TypeError("settings must be a Settings value")
        if not isinstance(dependencies, Dependencies):
            raise TypeError("dependencies must be a Dependencies value")
        if not isinstance(lifecycle, Lifecycle):
            raise TypeError("lifecycle must be a Lifecycle value")
        self._settings = settings
        self._dependencies = dependencies
        self._lifecycle = lifecycle
        self._database = database

    # ------------------------------------------------------------ properties

    @property
    def settings(self) -> Settings:
        return self._settings

    @property
    def dependencies(self) -> Dependencies:
        return self._dependencies

    @property
    def lifecycle(self) -> Lifecycle:
        return self._lifecycle

    @property
    def state(self) -> LifecycleState:
        return self._lifecycle.state

    @property
    def database(self) -> Database:
        return self._database

    @property
    def available_tools(self) -> tuple[str, ...]:
        registry = self._dependencies.require("registry")
        return tuple(sorted(registry.enabled()))

    # ---------------------------------------------------------------- create

    @classmethod
    def create(cls, settings: Settings | None = None) -> "Application":
        """Build every component from the settings, without starting anything."""
        settings = settings or get_settings()
        settings.ensure_directories()
        configure_logging(settings.log_level)

        database = Database(settings.db_path)
        conversations = ConversationRepository(database)
        adapter = build_model()
        registry = default_registry(str(settings.docs_path))
        audit = AuditLog(database)
        custodian = DataCustodian(database, audit)
        library = KnowledgeLibrary(database, settings.docs_path, audit)
        presence = OwnerPresence(settings.home)
        presence.ensure()
        approvals = ApprovalStore(database, audit, ttl_seconds=DEFAULT_TTL_SECONDS)
        engine = ToolEngine(
            registry, audit, approvals=approvals, max_calls_per_minute=60
        )
        tasks = TaskQueue(database, audit, Quotas())
        orchestrator = Orchestrator(
            adapter,
            available_tools=registry.enabled(),
            library=library,
            engine=engine,
        )

        dependencies = Dependencies(
            settings=settings,
            database=database,
            conversations=conversations,
            adapter=adapter,
            registry=registry,
            audit=audit,
            custodian=custodian,
            library=library,
            presence=presence,
            approvals=approvals,
            engine=engine,
            tasks=tasks,
            orchestrator=orchestrator,
            clock=Clock(),
            identifiers=Identifiers(),
            events=EventBus(),
        )

        # The order matters: the database first, then the tasks that were left
        # running, then the tools those tasks will call.
        lifecycle = Lifecycle(
            (
                Step("database", start=database.health),
                Step("tasks", start=tasks.recover),
                Step("tools", start=lambda: len(registry.enabled())),
            )
        )
        return cls(settings, dependencies, lifecycle, database)

    # --------------------------------------------------------------- control

    def start(self) -> tuple[str, ...]:
        """Start the components in order."""
        return self._lifecycle.start()

    def stop(self) -> tuple[str, ...]:
        """Stop the components in reverse order, then close the database."""
        stopped = self._lifecycle.stop()
        self._database.close()
        return stopped

    def close(self) -> tuple[str, ...]:
        """Alias for :meth:`stop`, for callers that use a context manager."""
        return self.stop()

    def component(self, name: str) -> Any:
        """One assembled component, or a clear error when it is missing."""
        return self._dependencies.require(name)

    def __enter__(self) -> "Application":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

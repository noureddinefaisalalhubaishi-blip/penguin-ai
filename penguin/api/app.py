"""The local API. Versioned, authenticated, loopback by default.

Routes are deliberately few in Phase 1: health proves the process, the database
and the token path work; settings proves authentication and redaction. Chat,
tools and tasks arrive in later phases and hang off the same versioned prefix.
"""

from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from penguin import __version__
from penguin.config import Settings, get_settings
from penguin.observability import configure_logging, get_logger
from penguin.storage import Database

logger = get_logger("penguin.api")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_directories()
    configure_logging(settings.log_level)

    database = Database(settings.db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info("penguin api started", extra={"event": "startup"})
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
    app.state.settings = settings
    app.state.database = database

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

    @app.get("/api/v1/health/details", dependencies=[Depends(require_token)])
    def health_details() -> dict[str, object]:
        return {
            "status": "ok",
            "database": database.health(),
            "settings": asdict(app.state.settings) | {"home": str(settings.home)},
        }

    return app


app = None  # created by the CLI, so importing the module has no side effects

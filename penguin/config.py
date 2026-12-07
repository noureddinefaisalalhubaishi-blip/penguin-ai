"""Settings for PENGUIN AI.

Everything has a working default so the server starts with nothing configured.
Secrets are never written to the repository: the API token lives in the data
directory, which is outside the tree.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_HOME = Path.home() / ".penguin"


def _env_path(name: str, fallback: Path) -> Path:
    raw = os.environ.get(name)
    return Path(raw).expanduser() if raw else fallback


def _read_or_create_token(path: Path) -> str:
    """The API token: from the environment when given, else a local file.

    File permissions are 0600. A token is generated once and reused, so a
    restart does not invalidate the interface's session.
    """
    if candidate := os.environ.get("PENGUIN_API_TOKEN"):
        return candidate
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(32)
    path.write_text(token, encoding="utf-8")
    path.chmod(0o600)
    return token


@dataclass(frozen=True)
class Settings:
    home: Path = field(default_factory=lambda: _env_path("PENGUIN_HOME", DEFAULT_HOME))
    host: str = field(default_factory=lambda: os.environ.get("PENGUIN_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("PENGUIN_PORT", "8412")))
    log_level: str = field(default_factory=lambda: os.environ.get("PENGUIN_LOG_LEVEL", "info"))

    @property
    def db_path(self) -> Path:
        return self.home / "penguin.db"

    @property
    def docs_path(self) -> Path:
        return self.home / "documents"

    @property
    def token_path(self) -> Path:
        return self.home / "api_token"

    def ensure_directories(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        self.docs_path.mkdir(parents=True, exist_ok=True)
        try:
            self.home.chmod(0o700)
        except OSError:
            pass  # windows and some mounts refuse; not fatal

    def api_token(self) -> str:
        return _read_or_create_token(self.token_path)

    def public_view(self) -> dict[str, object]:
        """What the interface may see: no token, no secrets."""
        return {
            "home": str(self.home),
            "host": self.host,
            "port": self.port,
            "log_level": self.log_level,
            "database": str(self.db_path),
        }


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings_for_tests() -> None:
    global _settings
    _settings = None

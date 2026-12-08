"""Owner presence: proof that the person at the machine is the owner.

A bearer token proves a *client* was given the token. It does not prove the owner
is present — a background process, a copied token or a page in another tab would
pass the same check. So granting a sensitive approval needs a second, separate
thing: a secret that lives only on the owner's own disk, in their own file, with
``0600`` permissions.

This is deliberately *not* called a fingerprint, a passkey or biometrics: no
sensor is involved and nothing is enrolled. It is a local key, read from a path
only the owner's account can read, and compared in constant time. Anyone with
that account's file access can use it, which is exactly the honest limit of the
claim.

The key is generated locally on first run. It is never written to the database,
never logged, and never returned by the API.
"""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path

KEY_FILENAME = "owner.key"
HEADER = "x-penguin-owner"


class OwnerPresence:
    def __init__(self, home: Path) -> None:
        self.home = Path(home)
        self.path = self.home / KEY_FILENAME
        self._key: str | None = None

    # ---- setup ---------------------------------------------------------
    def ensure(self) -> str:
        """Create the key if it is not there, and return it (for local use only)."""
        if self.path.exists():
            self.path.chmod(0o600)
            return self.read()
        self.home.mkdir(parents=True, exist_ok=True)
        key = secrets.token_urlsafe(32)
        # O_EXCL: never overwrite an existing key, even if two processes start
        # at the same moment.
        descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(key + "\n")
        self._key = key
        return key

    def read(self) -> str:
        if self._key is None:
            self._key = self.path.read_text(encoding="utf-8").strip()
        return self._key

    # ---- check ---------------------------------------------------------
    def configured(self) -> bool:
        return self.path.exists()

    def verify(self, presented: str | None) -> bool:
        """Constant-time comparison against the local key."""
        if not presented:
            return False
        if not self.configured():
            return False
        try:
            expected = self.read()
        except OSError:
            return False
        return hmac.compare_digest(presented.strip(), expected)

    def mode(self) -> int:
        """The file's permission bits, so a test can prove they are 0600."""
        return self.path.stat().st_mode & 0o777

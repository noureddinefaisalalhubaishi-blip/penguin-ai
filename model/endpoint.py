"""Where the model server is allowed to be.

A local-first platform should not be able to send a conversation to a stranger
because of one environment variable. So the endpoint is classified before an
adapter is built:

- ``local``: loopback only — ``127.0.0.1``/``::1``/``localhost``, or any address
  in ``127.0.0.0/8``. This is the default and needs no permission.
- ``remote``: anything else. Refused unless the owner sets
  ``PENGUIN_ALLOW_REMOTE_MODEL=1`` explicitly, and the refusal says how.
- ``invalid``: not an http(s) URL with a host.

The refusal returns the stub adapter rather than a half-built remote one, so a
misconfiguration answers locally instead of leaking.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

ENV_ALLOW_REMOTE = "PENGUIN_ALLOW_REMOTE_MODEL"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0"}


class EndpointRefused(ValueError):
    """The configured model endpoint is not allowed."""


def classify(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return "invalid"
    host = parsed.hostname.lower()
    if host in LOOPBACK_HOSTS or host.startswith("127."):
        return "local"
    return "remote"


def allow_remote() -> bool:
    return os.environ.get(ENV_ALLOW_REMOTE, "").strip() in {"1", "true", "yes"}


def check(url: str) -> str:
    """Return the endpoint if it may be used, or raise ``EndpointRefused``."""
    kind = classify(url)
    if kind == "local":
        return url
    if kind == "invalid":
        raise EndpointRefused(
            f"'{url}' is not an http(s) URL with a host; refusing to use it."
        )
    if allow_remote():
        return url
    raise EndpointRefused(
        "The model endpoint is not on this machine. A local-first install refuses "
        f"a remote host unless the owner sets {ENV_ALLOW_REMOTE}=1 explicitly."
    )

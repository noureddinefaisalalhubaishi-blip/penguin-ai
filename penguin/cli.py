"""``penguin`` — start the local API.

    python -m penguin.cli           # or: penguin
    penguin --host 127.0.0.1 --port 8412

Prints the token file location, never the token itself.
"""

from __future__ import annotations

import argparse
import sys

from penguin.config import get_settings
from penguin.observability import configure_logging


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="penguin", description="PENGUIN AI local server")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--log-level", default=settings.log_level)
    args = parser.parse_args(argv)

    settings.ensure_directories()
    configure_logging(args.log_level)
    settings.api_token()  # create it now, so the first request has one

    import uvicorn

    from penguin.api import create_app

    print(f"PENGUIN AI data directory: {settings.home}")
    print(f"API token file: {settings.token_path} (send it as 'Authorization: Bearer …')")
    print(f"Listening on http://{args.host}:{args.port}")
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_config=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())

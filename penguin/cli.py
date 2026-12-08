"""``penguin`` — start the local API, or take a backup.

    python -m penguin.cli                      # or: penguin
    penguin --host 127.0.0.1 --port 8412
    penguin backup --to ~/penguin-backup.tar.gz
    penguin restore --from ~/penguin-backup.tar.gz --into ~/restored

Prints the token file location, never the token itself. ``backup`` and ``restore``
are the CLI B-011 asked for: the module in ``penguin/backup/`` is tested, and these
two commands are the only way the shipped code reaches it. No timer, no automatic
backup, and nothing runs on the server side.
"""

from __future__ import annotations

import argparse
import json
import sys

from penguin.config import get_settings
from penguin.observability import configure_logging


def _serve(args: argparse.Namespace) -> int:
    settings = get_settings()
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


def _backup(destination: str) -> int:
    """Write one archive of the data folder. A refusal is reported, never raised."""
    from penguin.backup import BackupError, create_backup

    settings = get_settings()
    try:
        summary = create_backup(settings.home, destination)
    except BackupError as error:
        print(f"backup refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary.as_dict(), indent=2))
    print("The archive holds the database, the knowledge index and the documents.")
    return 0


def _restore(archive: str, into: str) -> int:
    """Extract an archive into an empty folder, verifying every file as it writes."""
    from penguin.backup import BackupError, restore_backup

    try:
        summary = restore_backup(archive, into)
    except BackupError as error:
        print(f"restore refused: {error}", file=sys.stderr)
        for failure in getattr(error, "failures", ()):
            print(f"  {failure}", file=sys.stderr)
        return 1
    print(json.dumps(summary.as_dict(), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="penguin", description="PENGUIN AI local server")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--log-level", default=settings.log_level)
    commands = parser.add_subparsers(dest="command")

    backup = commands.add_parser("backup", help="write one archive of the data folder")
    backup.add_argument("--to", required=True, help="the .tar.gz file to write")

    restore = commands.add_parser("restore", help="extract an archive into an empty folder")
    restore.add_argument("--from", dest="archive", required=True, help="the .tar.gz to read")
    restore.add_argument("--into", required=True, help="an empty folder to write into")

    args = parser.parse_args(argv)

    if args.command == "backup":
        return _backup(args.to)
    if args.command == "restore":
        return _restore(args.archive, args.into)
    return _serve(args)


if __name__ == "__main__":
    sys.exit(main())

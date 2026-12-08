# penguin_server

Native run and connection server for PENGUIN.

## Responsibility

Own the process lifecycle and the connection handling: accept, refuse, bound,
close. It is the component that decides how many things may happen at once and
what happens to the ones that may not.

## Boundaries

- **May** manage listeners, connections, timeouts, worker counts and shutdown.
- **May not** decide what a request *means* — that belongs to `penguin_api` — nor
  validate a payload, which belongs to `penguin_validator`.
- **May not** import another tool from this ecosystem.

## Standard library only

`socket`, `selectors`, `threading`, `asyncio`, `signal`, `time` — the standard
library. No ASGI server, no third-party framework, no async HTTP library.

## Current state

Skeleton. `src/penguin_server/__init__.py` exists and declares the package.
Nothing listens on anything, and no port is opened by this repository.

## When implementation starts

The first module will be a bounded listener with an explicit concurrency limit
and an explicit shutdown, tested against a real local socket.

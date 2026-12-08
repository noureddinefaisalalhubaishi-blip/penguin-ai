# penguin_api

Native API interfaces and services for PENGUIN.

## Responsibility

Define and serve PENGUIN's own request/response surface: the shapes a caller
sends, the shapes that come back, and the rules for both. It owns the vocabulary
of the API and nothing else — no storage, no networking, no model calls.

## Boundaries

- **May** define request and response schemas, routing concepts, status code
  meanings, and the validation entry points that callers use.
- **May not** open sockets, read the database, call a model, or depend on the
  web frameworks the current application uses.
- **May not** import another tool from this ecosystem.

## Standard library only

`http`, `json`, `typing`, `dataclasses`, `enum` — the standard library. FastAPI,
Uvicorn and Pydantic are explicitly **not** allowed here, even though the
application uses them today; these tools must be able to exist without them.

## Current state

Skeleton. `src/penguin_api/__init__.py` exists and declares the package. There
is no implementation, no route, and no test beyond the package's own import.

## When implementation starts

The first module will be the request/response vocabulary, because everything
else — server, validator, network — is written against it.

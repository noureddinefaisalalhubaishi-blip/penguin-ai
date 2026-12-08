# penguin_network

Native HTTP communication layer for PENGUIN.

## Responsibility

Speak HTTP on PENGUIN's own terms: build a request, send it, read a response,
bound what comes back, and refuse the things that must never be fetched. This is
the layer that makes "local first" a property of the code rather than a promise
in a document.

## Boundaries

- **May** build and parse HTTP messages, enforce scheme and host rules, apply
  timeouts and size limits, and refuse loopback or private destinations when the
  configured policy says so.
- **May not** decide what the response *means* (`penguin_api`), nor validate the
  body (`penguin_validator`).
- **May not** import another tool from this ecosystem.

## Standard library only

`http.client`, `ssl`, `socket`, `urllib.parse`, `ipaddress` — the standard
library. HTTPX, `requests` and `urllib.request` are not used: `urllib.request`
because it hides redirects and proxies behind convenience this layer needs to
see.

## Current state

Skeleton. `src/penguin_network/__init__.py` exists and declares the package. No
request is made and no connection is opened by this code.

## When implementation starts

The first module will be the destination policy — allowed schemes, allowed
hosts, forbidden address ranges — because a client that can be pointed anywhere
is a vulnerability, not a feature.

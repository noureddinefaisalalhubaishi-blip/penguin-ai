# Architecture

The four tools exist because PENGUIN AI currently borrows FastAPI, Uvicorn,
Pydantic and HTTPX. Those are good libraries, and they are also a dependency on
other people's decisions. This directory is the path to owning that layer
without pretending the work is done.

## The pieces and the direction of dependency

```
            caller
               │  request / response vocabulary
        ┌──────▼──────┐
        │ penguin_api │  shapes, meanings, status codes
        └──────┬──────┘
               │ asks, never reaches in
   ┌───────────┼───────────┐
   │           │           │
┌──▼───────┐ ┌─▼──────────┐ ┌▼──────────────┐
│ validator│ │   server    │ │ network       │
│ rules    │ │ lifecycle   │ │ HTTP client   │
└──────────┘ └───────┬──────┘ └───────────────┘
                     │ bytes
                     ▼
                 the outside
```

Latin help: **`penguin_api` may not be imported by the other three.** The API
vocabulary is a contract; a contract that depends on its implementers is not a
contract. The other three are leaves: none imports another.

## What each tool owns

| Tool | Owns | Must never own |
|---|---|---|
| `penguin_api` | request/response shapes, status semantics | sockets, storage, model calls |
| `penguin_server` | listening, concurrency, shutdown | payload meaning, validation |
| `penguin_validator` | rules and structured errors | transport, storage |
| `penguin_network` | HTTP messages, destination policy | response semantics |

## Shared folders

- `shared/interfaces/` — the seams between tools, written down before they are
  coded. An interface here is a document until two tools need it, and then it
  becomes a small module both import instead of each other.
- `shared/contracts/` — the promises made to callers: version rules, error
  shapes, compatibility guarantees.

## Relationship to the application

None, yet. PENGUIN AI keeps running on its current stack. `integration/` is where
a future adapter would live, and it stays empty until a tool has something real
and tested to offer. Wiring earlier would couple an unfinished tool to a working
application and risk both.

## Non-goals for this round

- No implementations, no packaging, no CI, no dependency on the application.
- No removal of the current stack. FastAPI still serves PENGUIN AI today; this
  directory is how that changes one day, not a switch that flips now.

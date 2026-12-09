# PENGUIN NATIVE ECOSYSTEM

Four native tools that run beside PENGUIN AI without borrowing any of its
machinery, or anyone else's. Each tool is written, tested and documented in its
own folder, and each one is independent of the other three.

## The four tools

| Tool | Responsibility | Status |
|---|---|---|
| `penguin_validator` | Native data validation | implemented, 130 tests |
| `penguin_api` | Native API interfaces and services | implemented, 250 tests |
| `penguin_server` | Native run and connection server | implemented, 137 tests |
| `penguin_network` | Native HTTP communication layer | implemented, 209 tests |

Each tool carries its own `src/`, its own `tests/` and its own `README.md`, and
its tests pass on a clean clone of `main`.

## The rules this structure is built on

1. **Python standard library only.** No FastAPI, no Uvicorn, no Pydantic, no
   HTTPX, no third-party package of any kind, in these four tools.
2. **Nothing copied and renamed.** Any code here is written for PENGUIN or it is
   not here.
3. **Independent folders.** Each tool carries its own `src/`, its own `tests/`,
   and its own `README.md`. One tool never imports another.
4. **Not wired to PENGUIN AI yet.** `integration/` holds the future seam, and
   only the future seam.
5. **No claims.** A document may describe a plan; it may not describe a feature
   as finished when it is not.

## Layout

```
native_ecosystem/
├── penguin_api/        src/penguin_api/  tests/  README.md
├── penguin_server/     src/penguin_server/  tests/  README.md
├── penguin_validator/  src/penguin_validator/  tests/  README.md
├── penguin_network/    src/penguin_network/  tests/  README.md
├── shared/             interfaces/  contracts/
├── integration/        README.md (the future seam, nothing else)
├── docs/               ARCHITECTURE.md  SECURITY.md  COMPATIBILITY.md
└── README.md
```

## Where to read next

- `docs/ARCHITECTURE.md` — how the four tools relate, and what they must not share.
- `docs/SECURITY.md` — the threat model of a system that must assume a hostile
  network and a curious local process.
- `docs/COMPATIBILITY.md` — what may change, what may not, and how a version is
  declared.

## What is not here, on purpose

- No `pyproject.toml` per tool yet: packaging is a decision for the round in
  which a tool gets its first real module.
- No CI: there is no runner in this repository, and adding one is not a decision
  this directory may make on its own.
- No wiring into PENGUIN AI: `integration/` is still only the seam.

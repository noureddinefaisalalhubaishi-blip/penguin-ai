# Technology decisions

Each record states the decision, the reason, the cost, and what would change it.
Decisions are revisitable; the point is that they are written down.

## TDR-001 — Python 3.11 for the platform core

**Decision.** The core, model runtime glue, memory, knowledge, tool and task
engines are Python 3.11+.

**Why.** Local inference ecosystems (llama.cpp bindings, embedding models,
document parsers for PDF/DOCX/XLSX) are first-class in Python. The platform is
I/O-bound orchestration around a model process, which Python handles well, and
the owner can read and change it later without a compile step.

**Cost.** Slower than a compiled language on tight loops, heavier to deploy.
Mitigation: heavy work stays in the runtime process, not in Python loops.

**Would change if.** A single-binary distribution becomes necessary, or latency
measurements show Python overhead dominating.

## TDR-002 — llama.cpp (server mode) as the first model runtime

**Decision.** Local inference runs through llama.cpp's OpenAI-compatible server
on `127.0.0.1`, wrapped by a model adapter interface.

**Why.** CPU inference with quantisation is its strongest case; it needs no
account or telemetry; it runs on Linux, macOS and Windows; it streams tokens
over SSE; its license is permissive and fits an independent project. Because it
speaks the OpenAI-compatible dialect, the adapter also covers Ollama and LM
Studio, and a stub adapter can stand in for tests.

**Cost.** The runtime is an external binary, not a Python package: it must be
detected, versioned and configured.

**Would change if.** The owner's hardware makes another engine substantially
faster, or a licensing issue appears.

## TDR-003 — SQLite as the first data store

**Decision.** Conversations, memory, tasks, tool registrations and audit logs
live in SQLite (WAL mode) behind a small repository layer; embeddings may be
stored as blobs with cosine similarity computed in-process at first.

**Why.** Single user, local-first, zero operations, one file to back up, and the
whole thing moves with `cp`. A vector database is not justified before there is
more than one user or a corpus large enough to measure.

**Cost.** Limited concurrency; specialised vector indexing deferred.

**Would change if.** Multiple concurrent writers or a large corpus appear →
PostgreSQL with pgvector, behind the same repository interface.

## TDR-004 — FastAPI for the versioned local API

**Decision.** FastAPI with Pydantic models under `/api/v1/...`, bound to loopback
by default, with token authentication even locally.

**Why.** Typed request/response models double as the tool schema language, the
OpenAPI document is generated rather than hand-written, streaming chat responses
are native, and tests can drive the real endpoints through a test client.

## TDR-005 — Interface: server-rendered first, framework later

**Decision.** Phase 7 ships a server-rendered interface (HTML plus a small
amount of JavaScript) served by the same process; a component framework is
introduced only if interaction complexity demands it.

**Why.** It must work on a modest machine and from a phone browser without a
build toolchain the owner has to maintain. Chat, history, files, tasks, models,
tools, memory, knowledge, settings, health and logs are lists and forms before
they are an app.

## TDR-006 — Tests: pytest plus a stub model adapter

**Decision.** `pytest`, a `StubModelAdapter` returning deterministic text so the
whole request path is testable without a model, and one opt-in slow test that
drives the real runtime where it is installed.

**Why.** A test may only be reported as passing if it ran. The stub keeps CI
honest on machines that cannot host a model; the opt-in test proves the real
path on hardware that can.

## TDR-007 — One package, subsystem modules, target layout preserved

**Decision.** The target `apps/` and `packages/` structure is preserved as
directories inside one Python package, each a module with its own tests, rather
than seven separate installable distributions in Phase 1.

**Why.** Readers keep the architecture they were promised, while Phase 1 stays
installable in one command. Splitting into distributions later is a packaging
change, not a rewrite.

## TDR-008 — No mandatory network at import or start-up

**Decision.** Starting the server, reading conversations, listing tools and
running a stubbed turn must all work with the network interface down. Model
download is the only step that needs the network, and it is explicit.

**Why.** Local-first is a testable property, not a slogan; an accidental
telemetry or model-registry call at start-up would break the promise silently.

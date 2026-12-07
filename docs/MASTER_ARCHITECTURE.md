# Master architecture

## The shape of the system

```
              +---------------------------------------------+
              |            interface (browser)              |
              |  chat · history · projects · files · tasks   |
              |  models · tools · memory · knowledge · logs  |
              +----------------------+----------------------+
                                     | HTTP + token, loopback
              +----------------------v----------------------+
              |          API layer (/api/v1, FastAPI)       |
              +----------------------+----------------------+
                                     |
              +----------------------v----------------------+
              |                  CORE                       |
              |  request understanding · intent · planning  |
              |  task decomposition · tool selection ·      |
              |  model selection · response composition ·   |
              |  verification                               |
              +----+----------+----------+----------+--------+
                   |          |          |          |
        +----------v--+  +----v-----+  +-v--------+  +v---------------+
        |  reasoning  |  | planning |  |  memory  |  | knowledge/RAG  |
        +-------------+  +----------+  +----------+  +----------------+
                   |          |          |          |
              +----v----------v----------v----------v----------------+
              |              tool engine · task engine             |
              |  registry · discovery · router · sandbox · policy |
              +----------------------+----------------------------+
                                     |
              +----------------------v----------------------+
              |              model engine                   |
              | registry · loader · runtime · router ·      |
              | context · streaming · hardware · versions   |
              +----------------------+----------------------+
                                     | 127.0.0.1
              +----------------------v----------------------+
              |  llama.cpp server (external process, local) |
              +---------------------------------------------+

  Every layer above the model engine talks to it only through the adapter
  interface. Nothing above the API layer knows about HTTP clients for AI APIs.
```

## Subsystems and their single responsibility

| Subsystem | Owns | Never does |
|---|---|---|
| `core` | turning a request into a plan and a result | talk to a model API directly |
| `reasoning` | multi-step solving, alternatives, validation | invent tool results |
| `planning` | steps, dependencies, approval gates | execute anything |
| `memory` | conversation, session, project, preference, task, long-term records | decide what policy allows |
| `knowledge` | ingestion, chunking, indexing, retrieval, citations | fetch the web silently |
| `tools` | registration, discovery, permission checks, execution, logs | bypass the policy layer |
| `tasks` | queues, scheduling, retries, cancellation, progress | hold business logic |
| `model` | registry, loading, inference, streaming, hardware fit | know about tools |
| `security` | identity, permissions, secrets, audit | be optional |
| `storage` | repositories over SQLite | leak SQL upward |
| `api` | contract, validation, auth, versioning | contain reasoning |
| `interface` | presentation | hold state the API does not have |

## The request path, end to end

1. The interface posts to `POST /api/v1/chat` with a conversation id and text.
2. The API authenticates the token, validates the body, and hands it to `core`.
3. `core` loads recent conversation memory and the project context.
4. `reasoning` classifies intent and decides whether this is a single answer or
   a plan.
5. If a plan is needed, `planning` produces steps; steps that need a tool carry
   a tool id and arguments. Steps marked sensitive wait for approval.
6. `tools` resolves each step: the registry returns the tool contract, the
   permission manager checks the grant, the runtime executes it in the sandbox.
7. `model` is asked only for the parts that need language: interpretation,
   phrasing, reasoning over tool output. The router picks a model that fits the
   measured hardware and the required context length.
8. `core` composes the answer, attaches citations from `knowledge`, and records
   the turn in `memory`.
9. The audit log receives every tool call, permission decision and model
   invocation, without secrets.

## Where the boundaries are enforced

- **Model boundary.** `ModelAdapter` is the only interface to inference. A stub
  adapter exists for tests; llama.cpp, Ollama and LM Studio are all
  OpenAI-compatible, so one HTTP adapter covers them.
- **Tool boundary.** A tool never receives the process environment, the
  filesystem root, or the network by default. It receives declared arguments and
  a policy object that says what it may touch.
- **Data boundary.** Every read through `storage` is scoped to a workspace and
  user id; there is one user today, and the query shape already assumes more.
- **Process boundary.** The model runtime is a child process with a controlled
  port, so a model crash cannot take the API down.

## Deliberate non-goals for the foundation

- No distributed execution, no multi-tenant hosting, no model training.
- No tool marketplace; a registry with contracts and a few safe tools is the
  Phase 5 target.
- No fine-tuning pipeline; the training programme is a separate research track
  with its own feasibility gate (`MODEL_STRATEGY.md`).

## Failure behaviour

| Failure | Response |
|---|---|
| Model runtime missing | API starts, chat returns a clear "no local model configured" state, tools still list |
| Model too large for RAM | router refuses before loading, names the requirement and the largest model that fits |
| Tool crashes or times out | task marked failed with its exit reason; the turn continues with the partial result |
| Permission denied | the tool call is refused, logged, and reported to the user as policy, not as an error to retry |
| Disk full | writes fail closed; conversation is preserved, new turn refused with the reason |
| Network absent | everything except model download and optional integrations keeps working |

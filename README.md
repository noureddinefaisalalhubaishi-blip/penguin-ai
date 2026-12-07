# PENGUIN AI

An independent, local-first personal AI platform.
Owner: نور الدين فيصل الحبيشي.

PENGUIN AI is its own system: its own repository, model runtime, memory,
knowledge store, tool engine, task engine, API and interface. It is **not** an
extension of Freebuff, Claude, ChatGPT or any other application, and none of
them is a required component.

## Independence principles

1. Local-first. It runs on the owner's machine, and keeps working when the
   network does not.
2. No mandatory external AI API. A locally stored open-weight model is the
   default route.
3. No mandatory subscription, credit or commercial provider.
4. Optional integrations are optional: they can be removed and the system still
   starts and answers.
5. Third-party models keep their own licenses and limits. PENGUIN never claims
   to have made a model it did not train, and never works around a provider's
   access controls.

## Status

**Phase 0 — discovery and specification.** No application code yet, on purpose:
the architecture, hardware envelope, technology choices, security model, model
strategy, tool specification and acceptance criteria are being settled first.
Phase 1 (foundation) begins only when these documents are complete and the
owner has seen them.

## Documents

| Document | What it settles |
|---|---|
| `docs/MASTER_ARCHITECTURE.md` | the subsystems, their boundaries, and the request path |
| `docs/DEVELOPMENT_ROADMAP.md` | phases 0–10, one at a time, with exit criteria |
| `docs/HARDWARE_REQUIREMENTS.md` | what the machine must have, measured rather than assumed |
| `docs/TECHNOLOGY_DECISIONS.md` | the stack, and why, as decision records |
| `docs/SECURITY_ARCHITECTURE.md` | auth, permissions, sandboxing, audit, secrets |
| `docs/MODEL_STRATEGY.md` | platform vs model vs future training programme |
| `docs/TOOL_SYSTEM_SPECIFICATION.md` | the contract every tool must satisfy, designed for thousands |
| `docs/ACCEPTANCE_CRITERIA.md` | what "done" means for each phase, testably |

## License

MIT. Third-party notices are preserved as they are added.

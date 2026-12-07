# Model strategy

PENGUIN AI is a platform, not a model. This document settles which model, where it
runs, how big it may be, and what the system does when there is none.

## 1. The rule

No hosted AI provider is required, at any point, for the core to work. A model is
an **optional local component**, loaded from a file the owner already has.

The platform never claims to have trained a model, and never presents one vendor's
weights as its own.

## 2. Three routes, in order of preference

| Route | What it is | Needs | Status |
|---|---|---|---|
| **Stub** | deterministic adapter, echoes intent | nothing | default today |
| **Local server** | llama.cpp / Ollama speaking the OpenAI-compatible API on loopback | a local binary + a GGUF file | adapter exists (`PENGUIN_MODEL=local`) |
| **Built-in runner** | PENGUIN loads the GGUF itself | llama.cpp bindings | Phase 2 remainder |

Selection is by environment only, and only the owner changes it:

```
PENGUIN_MODEL=stub            # default; no network at all
PENGUIN_MODEL=local
PENGUIN_MODEL_URL=http://127.0.0.1:8080/v1
PENGUIN_MODEL_NAME=penguin-local
```

`PENGUIN_MODEL_URL` is the **only** outbound address the platform ever uses, and
with `stub` it uses none. That is verifiable: no other module in `penguin/`
imports an HTTP client.

## 3. Size classes, chosen by measurement

`penguin/model/hardware.py` measures RAM, cores and GPU, and never guesses. The
class follows the machine, not a marketing sheet:

| Measured RAM | Default class | Notes |
|---|---|---|
| under 4 GB | 1–2B at 4-bit | short context (2k), CPU only |
| 4–8 GB | 3–4B at 4-bit | the project default |
| 8–16 GB | 7–8B at 4-bit or q5 | 8k context |
| 16 GB+ | 8–14B at 4-bit | GPU offload if present |

A model is **never** downloaded by PENGUIN. The owner places the file and points
at it. Silent downloads would be an external action taken without approval.

## 4. What the model may and may not do

The model produces language. It does not choose tools, does not decide to act, and
is never trusted for facts it can retrieve. Concretely:

- the **planner is deterministic** (`penguin/planning`): a model-assisted planner
  may propose steps later, but the plan that executes is structural and checkable;
- **verification is mechanical** (`penguin/reasoning`): an empty answer, an echoed
  request, or a claim of an action that no tool performed all fail;
- **knowledge beats memory**: when a question is about the owner's documents, the
  retrieved chunk and its citation go into context, and an answer without a source
  must say so.

## 5. Context budget

Context is a local resource. The platform builds it in this order and stops when
the budget is spent: system prompt, retrieved sources (highest score first),
recent conversation turns (newest first), then the request. A truncated source is
marked truncated; nothing is silently cut.

## 6. Determinism and reproducibility

The stub adapter is part of the product, not a placeholder: every API path,
including chat and planning, is provable on a machine with no model and no
network. `penguin/model` never seeds randomness of its own.

## 7. Privacy

- Prompts and replies stay in the local database.
- The model server is loopback unless the owner deliberately sets another address,
  and `GET /api/v1/privacy` reports the adapter in use.
- Logs never record prompt text or tokens; only event names, counts and ids.

## 8. Known gaps

Stated rather than hidden:

1. No built-in runner yet: a model needs an external local server.
2. No embedding model: knowledge retrieval uses a hashed bag of words, which
   matches words, not meaning (see `penguin/knowledge/embeddings.py`).
3. No quantisation tooling or model verification (checksum of a GGUF file).
4. No multi-model routing beyond a single configured model.

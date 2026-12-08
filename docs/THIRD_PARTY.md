# Third-party components and licences

PENGUIN AI's own code is MIT (`LICENSE`). Every component below keeps its own
licence, and this file is the record of what is used, where, and under what terms.

The rule (D-010, `docs/INTERNAL_FIRST.md`): an open-source library is allowed when
building it here would be worse engineering, it must be removable, it must work
with no network at the moment of use, and its licence must be recorded here in the
same change that adds it.

## Runtime dependencies

| Component | Licence | Why it is here | Needed to start? |
|---|---|---|---|
| [fastapi](https://pypi.org/project/fastapi/) | MIT | the HTTP layer: routes, request validation, streaming responses | yes |
| [uvicorn](https://pypi.org/project/uvicorn/) | BSD-3-Clause | runs the ASGI app declared by FastAPI | yes |
| [pydantic](https://pypi.org/project/pydantic/) | MIT | request and response models in `penguin/api/app.py` | yes |
| [httpx](https://pypi.org/project/httpx/) | BSD-3-Clause | the model adapter's client, used only to reach the local model endpoint | only when a model endpoint is configured |

All four run inside the machine. None of them sends the owner's data anywhere; the
adapter refuses a non-loopback endpoint by default (D-006).

## Development-only

| Component | Licence | Why |
|---|---|---|
| [pytest](https://pypi.org/project/pytest/) | MIT | the test suite |

A development dependency is not shipped and is not part of the running system.

## Model artifacts (not in this repository)

| Artifact | Licence | Notes |
|---|---|---|
| Qwen3.5-0.8B, GGUF `Q4_K_M` (`unsloth/Qwen3.5-0.8B-GGUF`) | Apache-2.0 | weights only, downloaded by the owner, never committed |
| Llama 3.2 1B · Jais-3.0-0.9B | Llama 3.2 Community Licence · Apache-2.0 | recorded alternatives, not bundled |

A model under Apache-2.0 is redistributable with its notice; a model under a
community licence is not ours to relicense, and the LLaMA-family terms travel with
it. Weights are never stored in `penguin-ai`.

## Approved but not yet vendored

| Component | Licence | Plan |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT | approved by the owner (D-011): the engine is vendored under `vendor/llama.cpp/` with its `LICENSE` and a note of the exact commit, and reached only through our own wrapper in `penguin/runtime/`. Not added yet. |

When it is added, this table gains the commit hash and the wrapper's file names, and
`penguin-ai` continues to say plainly that the engine is llama.cpp's code under
MIT, not ours.

## Trial tools, not dependencies

| Tool | Licence | Role |
|---|---|---|
| [PocketPal AI](https://github.com/a-ghorbani/pocketpal-ai) | MIT | used on the owner's phone to trial a model before the runner exists. It is a host for a test, not a component of PENGUIN AI, and the project works with it uninstalled. |

## What the licences require of us

- **MIT** (fastapi, pydantic, pytest, llama.cpp, PocketPal, PENGUIN's own code):
  keep the copyright notice and the permission text with the code, and do not
  claim the work as ours alone.
- **BSD-3-Clause** (uvicorn, httpx): the same, plus no endorsement of derived work
  by the original authors' names.
- **Apache-2.0** (Qwen weights): keep the notice and the `NOTICE` file if one is
  shipped, and state any modification.
- **Nothing here may be relicensed.** The repository's MIT `LICENSE` covers our
  code; it does not relicense a dependency.

## How to change this file

Adding, removing or upgrading a dependency is one change: the code, the test, and
the row in this table. A dependency that appears in `pyproject.toml` and not here is
a documentation bug, and the review of the change should refuse it.

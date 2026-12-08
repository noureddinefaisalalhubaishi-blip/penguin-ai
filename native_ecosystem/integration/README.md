# Integration

This folder is for the **future** seam between PENGUIN NATIVE ECOSYSTEM and
PENGUIN AI. Today it holds this file and nothing else.

## Why it is empty

Wiring is not free. The moment an adapter exists, the application depends on it,
and the tool it wraps stops being free to change. So the rule is: a tool is
integrated only after it has real, tested behaviour worth depending on.

## What will live here

- Thin adapters that present a native tool behind an interface the application
  already understands — the same shape `penguin/runtime/bridge.py` uses for the
  model layer.
- Nothing else. No business logic, no duplicated rules, no second copy of a
  contract.

## What must never happen here

- Importing a tool directly from application code.
- Reaching into a tool's internals to work around a gap.
- Shipping an adapter for a tool that is still a skeleton.

## Timeline

Not scheduled. The owner decides the round, and this file will say which tool and
which version when it happens.

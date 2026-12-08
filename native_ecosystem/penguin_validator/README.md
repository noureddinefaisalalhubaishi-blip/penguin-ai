# penguin_validator

Native data validation for PENGUIN.

## Responsibility

Say whether a piece of data is acceptable, and if not, say precisely why: which
field, which rule, which value. One small vocabulary of rules, applied
consistently, with a refusal that a program and a person can both read.

## Boundaries

- **May** define rules, apply them, and produce structured errors.
- **May not** fetch, store or transmit the data it validates.
- **May not** import another tool from this ecosystem.

## Standard library only

`dataclasses`, `typing`, `re`, `json`, `decimal` — the standard library. No
Pydantic, no schema package, no marshmallow.

## Current state

Skeleton. `src/penguin_validator/__init__.py` exists and declares the package.
There is no rule and no validator yet; the documents describe intent, not work.

## When implementation starts

The first module will be the rule vocabulary and its error type, because both
`penguin_api` and `penguin_network` will refuse input and need one way to say so.

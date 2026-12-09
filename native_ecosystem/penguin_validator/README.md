# penguin_validator

Native data validation for PENGUIN AI: API payloads, tool arguments, config
values, file paths and task parameters.

## Purpose

Say whether a piece of data is acceptable, and if not, say precisely why: which
field, which rule, and a stable machine code. Expected invalid input comes back
as a result, not an exception.

The package may define rules, apply them, and produce structured errors. It may
not fetch, store or transmit the data it validates, and it may not import
another tool from this ecosystem. It is not wired to the PENGUIN AI
application: nothing imports it yet.

## Standard library only

`dataclasses`, `typing`, `re`, `json`. No Pydantic, no schema package. The code
is deterministic and free of side effects: no clock, no randomness, no
filesystem, no network.

## Public API

`penguin_validator` exports `validate`, `Validator`, `ValidationResult`,
`ValidationError`, `codes` and the rule constructors.

```python
from penguin_validator import validate, string, mapping, optional, boolean

result = validate(string(min_length=3), "hi")
result.ok            # False
result.first_error   # code="too_short", path="",
                     # message="must be at least 3 characters"
str(result.first_error)  # "root: must be at least 3 characters [too_short]"

task = mapping(
    required=["id", "title"],
    fields={
        "id": string(pattern=r"[a-z0-9-]+"),
        "title": string(min_length=1, max_length=200),
        "done": optional(boolean(), default=False),
    },
)
validate(task, {"id": "TASK 1", "title": "Write tests"}).error_paths  # ("id",)
```

The constructors are `string`, `integer`, `number`, `boolean`, `list_of`,
`mapping`, `enum`, `relative_path`, `all_of`, `any_of` and `optional`. Each
error carries a `path` (`user.tags[2]`, empty at the root), a `code` from
`codes` (never renumbered) and a short `message` that never repeats the value.
`ValidationResult` also offers `ok`, `first_error`, `error_paths`, `to_dict()`
and truth testing.

`Validator(rule, max_bytes=, max_depth=)` pairs a rule with its limits; its
`validate(value)` and `validate_json(text)` return the same result type.

## Limits

- payload size: 64 KiB units, checked before any rule runs;
- nesting depth: 32 levels, checked during the walk;
- regex pattern length: 512 characters, checked when the rule is built;
- regex subject length: 8192 characters when a pattern is present;
- path length 4096 characters, path depth 64 segments.

A unit is one character of text or one scalar or container entry, not an
encoded byte count.

### Hostile input

- A pattern with an unbounded quantifier on a repeating group (`(a+)+b`), a
  backreference, or an over-long pattern raises `ValueError` when the rule is
  built. It never reaches `re`.
- Paths are checked textually: absolute paths, drive letters, `..`, `.`, empty
  segments, NUL, backslashes and unlisted extensions are refused, with no
  filesystem access.
- No `eval`, no `exec`, no dynamic import, no clock, no randomness.
- Size is measured with an iterative walk that stops at the cap, so a deeply
  nested or self-referencing value cannot exhaust the Python stack.

## What it deliberately does not do

- It does not check the values of an object that has an unknown key; the whole
  object is refused.
- It does not coerce: `"42"` is not an integer, `1` is not a boolean, `1.0` is
  not an integer.
- It does not accept `None` unless a rule accepts it; `optional` covers
  absence, and an explicit `None` still fails the inner rule.
- It does not resolve paths, follow symlinks, parse URLs, generate schemas,
  serialise data or translate messages.
- It is not connected to the application, a database or the network.

## Modules and tests

`errors.py` (errors and results), `rules.py` (rules), `validators.py` (entry
points), `paths.py` (paths) and `limits.py` (caps and pattern safety).

```
python -m pytest native_ecosystem/penguin_validator/tests -q
```

The suite covers every rule at its boundaries, composed validators, invalid and
hostile input, and a performance smoke test of 100,000 simple validations.

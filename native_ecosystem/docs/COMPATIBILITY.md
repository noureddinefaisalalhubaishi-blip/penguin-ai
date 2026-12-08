# Compatibility

What may change between versions of these tools, what may not, and how a change
is announced.

## Versioning

Each tool is versioned on its own, with semantic versioning, once it has a
`pyproject.toml`. Before that, this directory has no version and no release — the
only honest statement is "skeleton".

## What is promised

- A published request/response shape keeps its field names, types and meanings
  for the life of a major version.
- An error keeps its shape: a code, a field when one applies, and a message that
  never contains the offending value.
- A rule keeps its meaning. Tightening a rule into a breaking change requires a
  major version and a note here.

## What may change without a major version

- Internal module layout inside a tool's `src/`.
- Performance characteristics, as long as the same input produces the same
  observable result.
- Documentation, including this file.

## Compatibility with PENGUIN AI

Nothing is promised yet, because nothing is connected. When `integration/` gets
its first adapter, the adapter is what the application depends on, not the tools:
an adapter may be replaced, and the application may stay. That seam is the only
thing this ecosystem is allowed to promise to the application in the first place.

## Compatibility with the standard library

The floor is the Python that PENGUIN AI already targets. These tools may not use
a standard-library feature that a fresh install of that Python lacks, and they
may not fall back to a third-party package to make up the difference.

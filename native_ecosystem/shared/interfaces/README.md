# Shared interfaces

Home for the seams between tools: the definitions that let `penguin_api` talk to
`penguin_server` and `penguin_network` without importing them.

## The rule

An interface lives here only when **two** tools need the same shape. One tool's
private types stay in that tool. This folder is not a dumping ground for shared
helpers; it is the place where a dependency is made safe.

## What belongs here

- A protocol a tool accepts, so any implementation can satisfy it.
- A small value object both sides pass, such as a refusal with a field and a
  reason.

## What does not

- Anything that imports the application (`penguin/`), or a third-party package.
- Concrete implementations. Interfaces only.

## Current state

Empty, deliberately. The first interface will be written when `penguin_api` and
`penguin_validator` both need one error vocabulary — and it will be added here by
moving the definition, not by copying it.

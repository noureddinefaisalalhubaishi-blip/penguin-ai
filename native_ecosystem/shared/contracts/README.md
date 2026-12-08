# Shared contracts

The promises PENGUIN makes to anyone who calls it, written down where they can
be checked rather than remembered.

## What a contract says

- The exact shape of what goes in and comes out.
- What every refusal means, and what it does not mean.
- What will not change without a version bump.

## What a contract does not do

- It does not describe implementation. A contract that names an internal module
  has stopped being a contract.
- It does not describe behaviour that has not been built. A contract for an
  unwritten tool is a wish; this folder holds promises, not wishes.

## Current state

Empty, deliberately. The first contract will cover the refusal shape shared by
all four tools, because that is the first place where inconsistency would cost
the caller real time.

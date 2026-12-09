### Hostile input

- A pattern with an unbounded quantifier on a repeating group (`(a+)+b`), a
  backreference, or an over-long pattern raises `ValueError` when the rule is
  built. It never reaches `re`.
- Paths are checked textually: absolute paths, drive letters, `..`, `.`, empty
  segments, NUL, backslashes and unlisted extensions are refused.
- No `eval`, no `exec`, no dynamic import, no clock, no randomness.

# Security architecture

The threat model here is not a hostile internet: it is a program that holds the
owner's private life on a machine they also use for everything else. The rules are
written for that.

## 1. Trust boundary

Everything inside `~/.penguin` is the owner's own data. Everything outside it is
someone else's until the owner says otherwise: other folders, the network, other
apps. PENGUIN crosses that boundary only through a declared scope or an explicit
approval.

## 2. Authentication

- One bearer token per installation, generated on first start with `secrets`, mode
  `0600`, never printed in logs.
- Compared with `hmac.compare_digest`, so timing reveals nothing.
- Every route requires it except `GET /api/v1/health`, which returns no data about
  the machine, only liveness and version.
- Wrong or missing token: `401`, no hint about which part was wrong.

## 3. Network posture

- The server binds `127.0.0.1` by default; binding elsewhere is an owner decision
  made in the environment, never a default.
- The only outbound connection the code can make is the model adapter, to
  `PENGUIN_MODEL_URL`. With the stub adapter, nothing leaves the machine.
- No telemetry, no analytics, no crash reporting, no update check.

## 4. Secrets

- Secrets live in files with mode `0600` or in the environment; never in the
  repository, never in a log, never in an error message.
- The logging layer redacts values whose key looks like a secret (`authorization`,
  `token`, `key`, `password`, `secret`) before writing.
- `GET /api/v1/settings` returns a public view only.

## 5. Data protection

- SQLite in WAL mode, one file the owner can copy; foreign keys on.
- Export, per-conversation delete, and a whole-data erase that requires the exact
  phrase `ERASE ALL PENGUIN DATA`. Refusals are audited.
- **Gap:** the database is not encrypted at rest yet (Phase 8). Until then the
  protection is the operating system's file permissions and the disk's encryption.
  That is stated in `docs/PRIVACY.md` rather than assumed away.

## 6. Audit

An append-only table records who did what, to what, and how it ended: chat turns,
exports, deletions, erasures, imports and refusals. Entries carry ids and outcomes,
never message bodies or file contents. The log is readable at `GET /api/v1/audit`
and survives an erase, on purpose.

## 7. Permission model

Reads inside scope need no approval. Writes, destructive actions and anything
leaving the machine need approval, and destructive actions need it every time.
Approval is a step in the plan, so it is visible before anything runs and is
audited when it is granted or refused.

## 8. Failure behaviour

- A failing turn never loses the owner's message: it is stored before generation.
- An error is streamed as an `error` event with a short message and is audited;
  the process does not crash and does not retry silently.
- A refused action returns a reason, never a fabricated success.

## 9. What is explicitly out of scope today

Encryption at rest, rate limiting, per-device sessions, token rotation, backups,
sandboxing of a shell tool, and multi-user access. Each is a Phase 8 item and is
listed as a gap in `docs/PRIVACY.md` and `docs/ACCEPTANCE_CRITERIA.md`.

## 10. Secret scanning, now that GitHub's is off

The repository is private (D-002, amended 2026-12-08). On a private repository
without GitHub Advanced Security, GitHub turns off **secret scanning** and **push
protection**: nothing upstream refuses a commit that contains a token any more. That
is a real loss of a guard, recorded here rather than discovered later.

What replaces it, inside the repository:

- `tests/test_no_secrets.py` — three tests that walk the working tree and fail the
  build if they find a token shape (`ghp_`, `github_pat_`, `gho_`, `sk-`, `AKIA`,
  `xoxb-`, `AIza`), a `BEGIN … PRIVATE KEY` block, or an assignment of a long value
  to `api_key` / `secret` / `password` / `access_token`; and if a real `.env` file,
  a `.pem` / `.key` / `.p12` / `.pfx` file, `id_rsa`, `id_ed25519` or `owner.key`
  exists anywhere in the tree. `.env.example` is a template and is allowed.
- the rule that a secret is never written into a file at all: the bearer token is
  generated at start-up and printed once, the owner key lives in
  `~/.penguin/owner.key` (0600) and is never logged (D-005).
- `.env` files are excluded from every search and every commit by policy; the
  template documents the variables and nothing else.

The scan is literal and narrow on purpose: it catches what a machine can refuse, not
what a person would notice. It runs with the rest of the suite, so a leak has to pass
232+ green tests to reach `main`, and a red one names the file.

What it does not do: search the history that is already pushed (a secret committed
and removed is still in the log, and rotating it is the only fix), scan images or
binaries, or replace reading a diff before it is committed.

# Security

A native HTTP layer and a connection server are exactly the two components most
likely to turn a private assistant into an open relay. This document states the
threat model before there is code to violate it.

## Threats considered

| Threat | Where it lands | Planned control |
|---|---|---|
| The client is pointed at an arbitrary host | `penguin_network` | destination policy: scheme allow-list, host allow-list, refusal of link-local and metadata ranges |
| A redirect moves a request somewhere forbidden | `penguin_network` | redirects are not followed silently; each hop is re-checked against the policy |
| A response is unbounded | `penguin_network` | explicit maximum body size and timeout, enforced while reading, not after |
| Slow or half-open connections exhaust the process | `penguin_server` | bounded concurrency and an idle timeout per connection |
| Input reaches logic unvalidated | `penguin_validator` | one rule vocabulary, one error shape, applied at the boundary |
| A secret is put in an error message | all four | errors carry field and rule, never the value; no request bodies or headers in logs |
| A dependency is compromised | the whole ecosystem | standard library only; nothing to compromise |

## Defaults that must hold

1. **Bind to loopback by default.** A server that listens on every interface
   without being asked is a bug, even on a phone.
2. **No proxy inheritance from the environment.** A silent `HTTP_PROXY` must not
   be able to redirect PENGUIN's traffic.
3. **No implicit redirects.** A 30x is a decision, not a step.
4. **No ambient credentials.** A request carries the headers it was given; it
   cannot pick up cookies or tokens from elsewhere in the process.
5. **Refusals are specific, values are not.** "`port` must be 1–65535" is fine;
   echoing the offending token is not.

## What this document is not

It is not an audit of code that does not exist. When the first module of each
tool is written, this file gains a section recording the tests that prove each
control, in the same way `docs/SECURITY_ARCHITECTURE.md` does for the
application.

## Standing boundary

The owner's rules apply here unchanged: no deletion of data, no external
service, no new dependency, and no change to a database or its schema without
explicit approval.

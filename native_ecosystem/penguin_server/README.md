# penguin_server

Native bounded connection server for PENGUIN.

## Purpose

Own the process lifecycle and the connection handling: accept, refuse, bound,
close. It decides how many connections may be open at once and what happens to
the ones that may not. It does not decide what a request means and it does not
validate a payload: it hands raw bytes to a caller-supplied handler and writes
back what the handler returns.

## Boundaries

- **May** manage listeners, connections, timeouts, concurrency and shutdown.
- **May not** parse HTTP, decide what a request means, or validate a payload.
- **May not** import another tool from this ecosystem.
- **May not** log payloads, headers or addresses.

## Standard library only

`socket`, `selectors`, `threading`, `signal`, `time`, `ipaddress`. No ASGI
server, no third-party framework, no async HTTP library.

## Public API

```python
from penguin_server import Server, ServerConfig, ServerState

def echo(data: bytes) -> bytes:
    return data

server = Server(echo, ServerConfig(port=0, max_connections=16))
host, port = server.start()      # binds 127.0.0.1 by default
...
server.stop()                    # stop accepting, drain, close
server.state                     # ServerState.STOPPED
```

The handler is the only seam. It receives the bytes read from one connection
and returns the bytes to write back. The server reads until the peer
half-closes, the request cap is passed, or a timeout expires; then it calls the
handler once.

Lifecycle: `created` → `running` → `stopping` → `stopped`. A move that the
current state does not allow raises `StateError` with the state and the
operation in the message. `stop()` is safe to call twice and safe on a server
that never started.

Shutdown from a signal handler:

```python
import signal
from penguin_server import Server, ServerConfig, install_signal_handlers

server = Server(echo, ServerConfig(port=8080))
previous = server.install_signal_handlers()   # SIGINT, SIGTERM
server.start()
server.wait()                                 # blocks until a signal arrives
server.stop()                                 # called from the owning thread
```

A signal handler only sets an event. It never takes a lock and never stops the
server itself.

## Configuration

| Field | Default | Rule |
|---|---|---|
| `host` | `127.0.0.1` | loopback literal or `localhost` |
| `port` | `0` | 0–65535; 0 asks the system for a free port |
| `backlog` | 64 | 1–65535 |
| `max_connections` | 32 | 1–1024 |
| `idle_timeout` | 5.0 s | > 0, at most 3600 |
| `read_timeout` | 15.0 s | > 0, at least `idle_timeout` |
| `write_timeout` | 5.0 s | > 0 |
| `max_request_bytes` | 64 KiB | 1–16 MiB |
| `max_response_bytes` | 1 MiB | 1–16 MiB |
| `shutdown_deadline` | 5.0 s | ≥ 0 |
| `allow_non_loopback` | `False` | must be `True` to bind a non-loopback address |

A bad value raises `ConfigError` before a socket exists. The message names the
field and the rule, never the value.

## Limits and refusal

- When every connection slot is busy, a new connection is accepted and closed
  at once, and counted as `refused`. Nothing waits in an unbounded queue.
- The idle timeout is the longest silence allowed between two reads. The read
  timeout bounds the whole read. Both are checked before each wait.
- A request larger than `max_request_bytes` is cut off; the handler is not
  called.
- A handler that raises, returns a non-bytes value, or returns more than
  `max_response_bytes` closes that connection and counts as `failed`.
- `server.stats()` returns `accepted`, `refused`, `completed`, `failed`,
  `active` and the state. No payload is kept.

## Deliberately not here

- No HTTP parsing, no request line, no headers, no status codes.
- No validation, no routing, no storage, no model calls.
- No TLS, no proxy protocol, no keep-alive, no pipelining.
- No logging of any kind, and no metrics endpoint.
- No thread pool tuning beyond the connection cap; one thread per active
  connection, bounded by `max_connections`.

## Modules and tests

`config.py` (bounds and validation), `state.py` (lifecycle), `listener.py`
(listener and connection), `server.py` (accept loop, worker cap, stop),
`shutdown.py` (signal-safe shutdown flag).

```
python -m pytest native_ecosystem/penguin_server/tests -q
```

The suite covers configuration boundaries, state transitions, a real loopback
socket end to end, invalid and hostile input, the security controls listed in
`docs/SECURITY.md`, and 1,000 sequential connections.

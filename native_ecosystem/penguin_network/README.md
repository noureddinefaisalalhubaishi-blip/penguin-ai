# penguin_network

Native HTTP communication layer for PENGUIN.

## Purpose

Speak HTTP on PENGUIN's own terms: build a request, check the destination, send
it, read a bounded response, and refuse what must never be fetched. This is the
layer that makes "local first" a property of the code rather than a promise in a
document.

## Boundaries

- **May** build and parse HTTP messages, enforce scheme and host rules, apply
  timeouts and size limits, and refuse loopback, private, link-local,
  unique-local and metadata destinations unless the policy says otherwise.
- **May not** decide what a response means, or validate a body.
- **May not** import another tool from this ecosystem.

## Standard library only

`http.client`, `ssl`, `socket`, `urllib.parse`, `ipaddress`, `json`, `time`.
HTTPX, `requests` and `urllib.request` are not used: `urllib.request` hides
redirects and proxies behind convenience this layer needs to see.

## Public API

```python
from penguin_network import Client, ClientConfig, DestinationPolicy

policy = DestinationPolicy(
    schemes=("https",),
    allowed_hosts=("api.example.com", "*.example.com"),
)
client = Client(ClientConfig(policy=policy, max_body_bytes=256 * 1024))

response = client.request("GET", "https://api.example.com/items?tag=a")
response.status        # 200
response.ok            # True
response.headers.get("content-type")
response.body          # bytes
response.text          # decoded, never raises
```

A request can be built and checked before it is sent:

```python
from penguin_network import Request

built = Request.build("POST", "https://api.example.com/items",
                      [("Content-Type", "application/json")], b'{"a":1}')
if not built.ok:
    built.error.code, built.error.stage, built.error.message
else:
    response = client.send(built.request)
```

Redirects are a decision, not a step. `send` returns the 30x. The helper
re-checks the policy on every hop and stops at a hard limit:

```python
response = client.follow_redirects(built.request, max_redirects=3)
```

Every failure is one type with a stable code and the stage that failed:

```python
from penguin_network import NetworkError, ErrorCode, Stage

try:
    client.request("GET", "https://example.com/")
except NetworkError as failure:
    failure.code    # ErrorCode.ADDRESS_FORBIDDEN
    failure.stage   # Stage.POLICY
    failure.to_dict()
    # {"code": "address_forbidden", "message": "...", "stage": "policy"}
```

## Destination policy

The policy runs before a socket exists. It checks the scheme, the host pattern,
and **every address the host resolves to**, not only the name.

| Field | Default | Meaning |
|---|---|---|
| `schemes` | `("https",)` | `http` is opt-in |
| `allowed_hosts` | `()` | empty means any host; `*.example.com` matches subdomains |
| `allow_loopback` | `False` | 127.0.0.0/8, ::1 |
| `allow_private` | `False` | 10/8, 172.16/12, 192.168/16 |
| `allow_link_local` | `False` | 169.254/16, fe80::/10 |
| `allow_unique_local` | `False` | fc00::/7 |
| `allow_metadata` | `False` | 169.254.169.254, fd00:ec2::254, 100.100.100.200 |
| `allow_ip_literals` | `False` | a URL with an address instead of a name |
| `resolver` | `None` | injectable for tests; the default is `getaddrinfo` |

Unspecified, multicast and reserved addresses are always refused.

## Limits

| Limit | Default |
|---|---|
| response body | 1 MiB, enforced while reading |
| request body | 1 MiB |
| headers | 100 entries, 64 KiB |
| URL | 2048 bytes |
| redirects | 5, hard limit 10 |
| connect timeout | 5 s |
| read timeout | 10 s |
| total timeout | 30 s |

A declared `Content-Length` over the cap is refused before reading. A body
without a declared length is read in chunks and cut off at the cap. A body
shorter than its declared length is a `truncated_body` error.

## No proxy, no credentials

The environment's `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY` are
never read. A request carries exactly the headers it was given, plus `Host`,
`User-Agent` and `Content-Length`. There is no cookie jar and no token store.

## Deliberately not here

- No response semantics, no routing, no validation, no storage, no model calls.
- No TLS configuration beyond the system default trust store.
- No connection reuse, no keep-alive pool, no HTTP/2, no compression handling.
- No automatic redirect following, no retries, no proxy support.
- No logging of URLs, headers or bodies.

## Modules and tests

`policy.py` (destination rules), `request.py` (URL and request), `response.py`
(status, headers, body), `client.py` (send and redirects), `headers.py`,
`errors.py`, `limits.py`.

```
python -m pytest native_ecosystem/penguin_network/tests -q
```

The suite uses a real loopback HTTP server on port 0 for every network test, and
never contacts the public internet.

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

## penguin_server: controls and the tests that prove them

The server is the first tool with code, so it is the first to record its
controls here. Every row names a test in
`native_ecosystem/penguin_server/tests/` that fails if the control is removed.

| Control | Test |
|---|---|
| Bind to loopback by default | `test_server_security.py::test_the_default_bind_is_loopback`, `::test_a_started_server_listens_on_loopback_only` |
| A non-loopback bind needs a named choice | `test_server_security.py::test_a_non_loopback_bind_is_refused_without_the_named_choice` |
| Bounded concurrency; excess connections refused at once | `test_server_security.py::test_the_connection_limit_is_enforced_under_a_burst`, `::test_a_refused_connection_is_closed_at_once` |
| Idle timeout closes a silent connection | `test_server_security.py::test_an_idle_connection_is_closed_by_the_idle_timeout` |
| Total read timeout bounds a slow sender | `test_server_security.py::test_a_slow_sender_is_cut_off_by_the_read_timeout` |
| Oversized request cut off before the handler | `test_server_security.py::test_an_oversized_request_is_cut_off_before_the_handler` |
| Shutdown is idempotent and thread-safe | `test_server_security.py::test_shutdown_twice_is_safe`, `::test_shutdown_from_two_threads_is_safe` |
| No payload in an error, no logging | `test_server_security.py::test_a_handler_error_does_not_echo_the_payload`, `::test_the_package_does_not_log_payloads` |
| No dynamic execution, no foreign import | `test_server_security.py::test_the_package_has_no_dynamic_execution`, `::test_the_package_imports_no_other_tool_and_no_framework` |
| Refusals name the rule, not the value | `test_server_config.py::test_error_messages_do_not_echo_the_value` |

A signal handler only sets an event. `Server.stop` runs on the thread that owns
the server, so no lock is taken inside a handler.

## penguin_network: controls and the tests that prove them

Every row names a test in `native_ecosystem/penguin_network/tests/` that fails
if the control is removed. All network tests use a loopback server on port 0;
none contacts the public internet.

| Control | Test |
|---|---|
| Scheme allow-list, `https` by default | `test_network_policy.py::test_the_default_policy_allows_https_only`, `::test_http_is_opt_in` |
| Host allow-list, exact and wildcard | `test_network_policy.py::test_an_exact_host_pattern`, `::test_a_wildcard_host_pattern` |
| Metadata addresses refused | `test_network_security.py::test_a_metadata_address_is_refused` |
| Private, loopback and unique-local addresses refused | `test_network_security.py::test_a_private_or_loopback_address_is_refused` |
| Every resolved address is checked, not only the name | `test_network_policy.py::test_every_resolved_address_is_checked` |
| A redirect to a forbidden host is refused | `test_network_security.py::test_a_redirect_to_a_forbidden_host_is_refused` |
| Proxy environment variables are ignored | `test_network_security.py::test_proxy_environment_variables_are_ignored`, `::test_the_package_never_reads_a_proxy_variable` |
| No ambient credentials | `test_network_security.py::test_a_request_carries_only_the_headers_it_was_given`, `::test_a_process_cookie_is_not_picked_up` |
| Body cap enforced while reading | `test_network_security.py::test_the_body_cap_is_enforced_while_reading`, `test_network_client.py::test_a_declared_body_over_the_cap_is_refused_before_reading` |
| Timeouts enforced | `test_network_security.py::test_the_read_timeout_is_enforced` |
| No offending value in an error | `test_network_security.py::test_a_refused_host_is_not_echoed`, `::test_a_bad_header_value_is_not_echoed` |
| No dynamic execution, no forbidden client, no logging | `test_network_security.py::test_the_package_has_no_dynamic_execution`, `::test_the_package_uses_no_forbidden_client`, `::test_the_package_does_not_log` |

## What this document is not

It is not an audit of code that does not exist. When the first module of each
tool is written, this file gains a section recording the tests that prove each
control, in the same way `docs/SECURITY_ARCHITECTURE.md` does for the
application.

## Standing boundary

The owner's rules apply here unchanged: no deletion of data, no external
service, no new dependency, and no change to a database or its schema without
explicit approval.

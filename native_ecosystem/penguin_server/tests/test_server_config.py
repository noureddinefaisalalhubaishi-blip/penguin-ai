"""Configuration: defaults, boundaries and refused values."""

import dataclasses

import pytest

from penguin_server import (
    DEFAULT_HOST,
    DEFAULT_MAX_CONNECTIONS,
    DEFAULT_MAX_REQUEST_BYTES,
    DEFAULT_PORT,
    LOOPBACK_HOSTS,
    MAX_CONNECTIONS_LIMIT,
    MAX_REQUEST_BYTES_LIMIT,
    MAX_RESPONSE_BYTES_LIMIT,
    MAX_TIMEOUT,
    ConfigError,
    ServerConfig,
    is_loopback_host,
    normalise_host,
)


def test_defaults_are_loopback_and_ephemeral():
    config = ServerConfig()
    assert config.host == DEFAULT_HOST == "127.0.0.1"
    assert config.port == DEFAULT_PORT == 0
    assert config.max_connections == DEFAULT_MAX_CONNECTIONS
    assert config.max_request_bytes == DEFAULT_MAX_REQUEST_BYTES
    assert config.is_loopback is True
    assert config.allow_non_loopback is False


def test_config_is_frozen():
    config = ServerConfig()
    with pytest.raises(dataclasses.FrozenInstanceError):
        config.port = 1  # type: ignore[misc]


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "127.0.0.5", "::1", "localhost", "LOCALHOST", " 127.0.0.1 "],
)
def test_loopback_hosts_are_recognised(host):
    assert is_loopback_host(host) is True


@pytest.mark.parametrize(
    "host", ["0.0.0.0", "192.168.1.1", "10.0.0.1", "::", "example.com", "", None, 3]
)
def test_non_loopback_hosts_are_not_loopback(host):
    assert is_loopback_host(host) is False


def test_localhost_is_normalised_to_the_literal():
    assert normalise_host("localhost") == "127.0.0.1"
    assert normalise_host("::1") == "::1"


@pytest.mark.parametrize("host", ["example.com", "not a host", "", "1.2.3.4.5", None, 3])
def test_unknown_bind_address_is_refused(host):
    with pytest.raises(ConfigError):
        ServerConfig(host=host)


def test_non_loopback_needs_a_named_choice():
    with pytest.raises(ConfigError) as failure:
        ServerConfig(host="0.0.0.0")
    assert "allow_non_loopback" in str(failure.value)
    config = ServerConfig(host="0.0.0.0", allow_non_loopback=True)
    assert config.is_loopback is False


def test_allow_non_loopback_must_be_a_boolean():
    with pytest.raises(ConfigError):
        ServerConfig(allow_non_loopback="yes")  # type: ignore[arg-type]


@pytest.mark.parametrize("port", [0, 1, 80, 65535])
def test_port_boundaries_that_are_allowed(port):
    assert ServerConfig(port=port).port == port


@pytest.mark.parametrize("port", [-1, 65536, 100000, True, "80", 80.0, None])
def test_port_values_that_are_refused(port):
    with pytest.raises(ConfigError):
        ServerConfig(port=port)  # type: ignore[arg-type]


@pytest.mark.parametrize("backlog", [1, 64, 65535])
def test_backlog_boundaries_that_are_allowed(backlog):
    assert ServerConfig(backlog=backlog).backlog == backlog


@pytest.mark.parametrize("backlog", [0, -1, 65536, True, "64"])
def test_backlog_values_that_are_refused(backlog):
    with pytest.raises(ConfigError):
        ServerConfig(backlog=backlog)  # type: ignore[arg-type]


def test_max_connections_boundaries():
    assert ServerConfig(max_connections=1).max_connections == 1
    assert (
        ServerConfig(max_connections=MAX_CONNECTIONS_LIMIT).max_connections
        == MAX_CONNECTIONS_LIMIT
    )
    for value in (0, -1, MAX_CONNECTIONS_LIMIT + 1, True):
        with pytest.raises(ConfigError):
            ServerConfig(max_connections=value)


def test_max_request_bytes_boundaries():
    assert ServerConfig(max_request_bytes=1).max_request_bytes == 1
    assert (
        ServerConfig(max_request_bytes=MAX_REQUEST_BYTES_LIMIT).max_request_bytes
        == MAX_REQUEST_BYTES_LIMIT
    )
    for value in (0, -1, MAX_REQUEST_BYTES_LIMIT + 1):
        with pytest.raises(ConfigError):
            ServerConfig(max_request_bytes=value)


def test_max_response_bytes_boundaries():
    assert ServerConfig(max_response_bytes=1).max_response_bytes == 1
    for value in (0, -1, MAX_RESPONSE_BYTES_LIMIT + 1):
        with pytest.raises(ConfigError):
            ServerConfig(max_response_bytes=value)


def test_timeout_boundaries():
    config = ServerConfig(idle_timeout=0.001, read_timeout=0.001)
    assert config.idle_timeout == 0.001
    assert ServerConfig(idle_timeout=MAX_TIMEOUT, read_timeout=MAX_TIMEOUT).idle_timeout
    for value in (0, -1, MAX_TIMEOUT + 1, float("inf"), float("nan"), True, "1"):
        with pytest.raises(ConfigError):
            ServerConfig(idle_timeout=value, read_timeout=value)


def test_read_timeout_must_contain_one_idle_window():
    with pytest.raises(ConfigError):
        ServerConfig(idle_timeout=1.0, read_timeout=0.5)
    assert ServerConfig(idle_timeout=1.0, read_timeout=1.0).read_timeout == 1.0


def test_shutdown_deadline_may_be_zero():
    assert ServerConfig(shutdown_deadline=0).shutdown_deadline == 0.0
    with pytest.raises(ConfigError):
        ServerConfig(shutdown_deadline=-1)


def test_family_follows_the_address():
    import socket

    assert ServerConfig().family == socket.AF_INET
    assert ServerConfig(host="::1").family == socket.AF_INET6


def test_config_error_is_a_value_error():
    assert issubclass(ConfigError, ValueError)


def test_loopback_hosts_constant_is_loopback_only():
    assert all(is_loopback_host(host) for host in LOOPBACK_HOSTS)


def test_error_messages_do_not_echo_the_value():
    with pytest.raises(ConfigError) as failure:
        ServerConfig(host="secret-host-name")
    assert "secret-host-name" not in str(failure.value)
    with pytest.raises(ConfigError) as failure:
        ServerConfig(port=99999)
    assert "99999" not in str(failure.value)

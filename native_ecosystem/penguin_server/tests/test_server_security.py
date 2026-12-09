"""Security: loopback default, bounded concurrency, timeouts, caps, no leaks."""

import re
import socket
import threading
import time
from pathlib import Path

import pytest

from penguin_server import ConfigError, ServerConfig, ServerState

from server_test_helpers import exchange, wait_for

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "penguin_server"


def echo(data):
    return data


# ------------------------------------------------------------ loopback only


def test_the_default_bind_is_loopback():
    assert ServerConfig().host == "127.0.0.1"
    assert ServerConfig().is_loopback is True


def test_a_started_server_listens_on_loopback_only(server_factory):
    server = server_factory(echo)
    assert server.address[0] == "127.0.0.1"


def test_a_non_loopback_bind_is_refused_without_the_named_choice():
    for host in ("0.0.0.0", "192.168.1.10", "::"):
        with pytest.raises(ConfigError):
            ServerConfig(host=host)


def test_a_non_loopback_bind_is_possible_when_named():
    config = ServerConfig(host="0.0.0.0", allow_non_loopback=True)
    assert config.is_loopback is False


# ------------------------------------------------------- bounded concurrency


def test_the_connection_limit_is_enforced_under_a_burst(server_factory):
    def slow(data):
        time.sleep(0.5)
        return b"served"

    server = server_factory(slow, max_connections=1, idle_timeout=1.0, read_timeout=3.0)
    outcomes = []

    def client():
        try:
            outcomes.append(exchange(server.address, b"x", timeout=3.0))
        except OSError:
            outcomes.append(b"refused")

    threads = [threading.Thread(target=client) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=6.0)

    assert wait_for(lambda: server.stats().refused >= 1, timeout=5.0)
    stats = server.stats()
    assert stats.accepted + stats.refused == 6
    assert stats.completed >= 1
    assert b"served" in outcomes


def test_a_refused_connection_is_closed_at_once(server_factory):
    def slow(data):
        time.sleep(0.4)
        return b"served"

    server = server_factory(slow, max_connections=1, idle_timeout=1.0, read_timeout=3.0)
    first = socket.create_connection(server.address, timeout=2.0)
    try:
        first.sendall(b"hold")
        assert wait_for(lambda: server.stats().active == 1)
        second = socket.create_connection(server.address, timeout=2.0)
        try:
            second.settimeout(2.0)
            assert wait_for(lambda: server.stats().refused == 1, timeout=3.0)
            assert second.recv(1) == b""
        finally:
            second.close()
    finally:
        first.close()


# ------------------------------------------------------------------ timeouts


def test_an_idle_connection_is_closed_by_the_idle_timeout(server_factory):
    server = server_factory(echo, idle_timeout=0.2, read_timeout=2.0)
    client = socket.create_connection(server.address, timeout=2.0)
    try:
        client.settimeout(2.0)
        started = time.monotonic()
        assert client.recv(1) == b""
        assert time.monotonic() - started < 1.5
    finally:
        client.close()
    assert wait_for(lambda: server.stats().failed == 1)


def test_a_slow_sender_is_cut_off_by_the_read_timeout(server_factory):
    server = server_factory(echo, idle_timeout=0.3, read_timeout=0.3)
    client = socket.create_connection(server.address, timeout=2.0)
    try:
        client.settimeout(2.0)
        started = time.monotonic()
        # A byte every 0.1s keeps the idle window open, so only the total
        # read budget can stop this sender.
        while time.monotonic() - started < 1.5:
            try:
                client.sendall(b"a")
            except OSError:
                break
            time.sleep(0.1)
        assert client.recv(1) == b""
        assert time.monotonic() - started < 1.5
    finally:
        client.close()


# -------------------------------------------------------------- request cap


def test_an_oversized_request_is_cut_off_before_the_handler(server_factory):
    seen = []

    def record(data):
        seen.append(data)
        return b"ok"

    server = server_factory(record, max_request_bytes=8)
    assert exchange(server.address, b"x" * 100) == b""
    assert seen == []
    assert wait_for(lambda: server.stats().failed == 1)


def test_a_request_exactly_at_the_cap_is_served(server_factory):
    server = server_factory(echo, max_request_bytes=8)
    assert exchange(server.address, b"x" * 8) == b"x" * 8


# ---------------------------------------------------------------- shutdown


def test_shutdown_twice_is_safe(server_factory):
    server = server_factory(echo)
    server.stop()
    server.stop()
    assert server.state is ServerState.STOPPED


def test_shutdown_from_two_threads_is_safe(server_factory):
    server = server_factory(echo)
    errors = []

    def stopper():
        try:
            server.stop(deadline=1.0)
        except Exception as failure:  # pragma: no cover - would be a bug
            errors.append(failure)

    threads = [threading.Thread(target=stopper) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5.0)
    assert errors == []
    assert server.state is ServerState.STOPPED


# ------------------------------------------------------------- no leaks


def test_a_handler_error_does_not_echo_the_payload(server_factory):
    marker = "PAYLOAD-0123456789"

    def broken(data):
        raise ValueError(f"failed on {data.decode('utf-8', 'replace')}")

    server = server_factory(broken)
    assert exchange(server.address, marker.encode()) == b""
    assert wait_for(lambda: server.stats().failed == 1)
    assert marker not in repr(server.stats())


def test_config_errors_do_not_echo_the_value():
    with pytest.raises(ConfigError) as failure:
        ServerConfig(host="secret.example.com")
    assert "secret.example.com" not in str(failure.value)


def test_the_package_has_no_dynamic_execution():
    pattern = re.compile(r"(?<![\w.])(eval|exec|compile|__import__)\s*\(")
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        match = pattern.search(path.read_text(encoding="utf-8"))
        if match:
            offenders.append(f"{path.name}: {match.group(0)}")
    assert offenders == []


def test_the_package_imports_no_other_tool_and_no_framework():
    forbidden = (
        "penguin_api",
        "penguin_validator",
        "penguin_network",
        "fastapi",
        "uvicorn",
        "pydantic",
        "httpx",
        "asyncio",
    )
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not (stripped.startswith("import ") or stripped.startswith("from ")):
                continue
            for name in forbidden:
                if name in stripped.lower():
                    offenders.append(f"{path.name}: {stripped}")
    assert offenders == []


def test_the_package_does_not_log_payloads():
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "import logging" in text or "logging." in text:
            offenders.append(path.name)
    assert offenders == []

"""Integration: a real loopback socket, a handler, and a clean stop."""

import socket
import threading
import time

import pytest

from penguin_server import (
    Handler,
    Server,
    ServerConfig,
    ServerState,
    StateError,
)

from server_test_helpers import exchange, wait_for


def echo(data):
    return data


def test_start_and_stop_change_the_state(server_factory):
    server = server_factory(echo)
    assert server.state is ServerState.RUNNING
    assert server.address is not None
    assert server.address[1] > 0
    server.stop()
    assert server.state is ServerState.STOPPED


def test_a_new_server_is_created():
    server = Server(echo, ServerConfig())
    assert server.state is ServerState.CREATED
    assert server.address is None
    server.stop()
    assert server.state is ServerState.STOPPED


def test_echo_through_the_handler(server_factory):
    server = server_factory(echo)
    assert exchange(server.address, b"ping") == b"ping"


def test_the_handler_sees_the_exact_bytes(server_factory):
    seen = []

    def record(data):
        seen.append(data)
        return b"ok"

    server = server_factory(record)
    assert exchange(server.address, b"\x00\x01binary\xff") == b"ok"
    assert seen == [b"\x00\x01binary\xff"]


def test_an_empty_message_reaches_the_handler(server_factory):
    seen = []

    def record(data):
        seen.append(data)
        return b"empty"

    server = server_factory(record)
    assert exchange(server.address, b"") == b"empty"
    assert seen == [b""]


def test_many_sequential_requests(server_factory):
    server = server_factory(echo)
    for index in range(20):
        payload = f"message-{index}".encode()
        assert exchange(server.address, payload) == payload


def test_concurrent_requests(server_factory):
    server = server_factory(echo, max_connections=8)
    results = []

    def client(index):
        results.append(exchange(server.address, f"c{index}".encode()))

    threads = [threading.Thread(target=client, args=(index,)) for index in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5.0)
    assert sorted(results) == sorted(f"c{index}".encode() for index in range(8))


def test_stats_count_a_completed_request(server_factory):
    server = server_factory(echo)
    exchange(server.address, b"x")
    assert wait_for(
        lambda: server.stats().completed == 1 and server.stats().active == 0
    )
    stats = server.stats()
    assert stats.accepted == 1
    assert stats.refused == 0
    assert stats.failed == 0
    assert stats.active == 0
    assert stats.state is ServerState.RUNNING


def test_stop_twice_is_safe(server_factory):
    server = server_factory(echo)
    server.stop()
    server.stop()
    assert server.state is ServerState.STOPPED


def test_stop_before_start_is_safe():
    server = Server(echo, ServerConfig())
    server.stop()
    assert server.state is ServerState.STOPPED
    server.stop()
    assert server.state is ServerState.STOPPED


def test_start_twice_is_refused(server_factory):
    server = server_factory(echo)
    with pytest.raises(StateError):
        server.start()


def test_start_after_stop_is_refused(server_factory):
    server = server_factory(echo)
    server.stop()
    with pytest.raises(StateError):
        server.start()


def test_the_listening_socket_is_gone_after_stop(server_factory):
    server = server_factory(echo)
    address = server.address
    server.stop()
    with pytest.raises(OSError):
        socket.create_connection(address, timeout=1.0)


def test_a_handler_that_raises_closes_the_connection(server_factory):
    def broken(data):
        raise RuntimeError("handler bug")

    server = server_factory(broken)
    assert exchange(server.address, b"x") == b""
    assert wait_for(lambda: server.stats().failed == 1)
    assert server.state is ServerState.RUNNING


def test_a_handler_that_returns_text_is_refused(server_factory):
    server = server_factory(lambda data: "text")
    assert exchange(server.address, b"x") == b""
    assert wait_for(lambda: server.stats().failed == 1)


def test_a_handler_that_returns_oversized_output_is_refused(server_factory):
    server = server_factory(lambda data: b"x" * 100, max_response_bytes=10)
    assert exchange(server.address, b"in") == b""
    assert wait_for(lambda: server.stats().failed == 1)


def test_a_handler_that_returns_bytes_like_is_accepted(server_factory):
    server = server_factory(lambda data: bytearray(b"ok"))
    assert exchange(server.address, b"in") == b"ok"


def test_the_handler_must_be_callable():
    with pytest.raises(TypeError):
        Server(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Server(echo, {"port": 0})  # type: ignore[arg-type]


def test_the_handler_protocol_accepts_a_function():
    assert isinstance(echo, Handler)


def test_wait_returns_after_a_shutdown_request(server_factory):
    server = server_factory(echo)
    assert server.wait(0.01) is False
    assert server.request_shutdown() is True
    assert server.request_shutdown() is False
    assert server.wait(1.0) is True
    server.stop()
    assert server.state is ServerState.STOPPED


def test_stop_refuses_a_bad_deadline(server_factory):
    server = server_factory(echo)
    for value in (-1, True, "1"):
        with pytest.raises(ValueError):
            server.stop(deadline=value)
    assert server.state is ServerState.RUNNING


def test_stop_with_a_zero_deadline_still_stops(server_factory):
    server = server_factory(echo)
    server.stop(deadline=0)
    assert server.state is ServerState.STOPPED


def test_in_flight_work_finishes_within_the_deadline(server_factory):
    release = threading.Event()

    def slow(data):
        release.wait(2.0)
        return b"done"

    server = server_factory(slow, shutdown_deadline=2.0)
    result = {}

    def client():
        result["body"] = exchange(server.address, b"x")

    thread = threading.Thread(target=client)
    thread.start()
    assert wait_for(lambda: server.stats().active == 1)
    stopper = threading.Thread(target=server.stop, kwargs={"deadline": 2.0})
    stopper.start()
    time.sleep(0.05)
    release.set()
    thread.join(timeout=5.0)
    stopper.join(timeout=5.0)
    assert result["body"] == b"done"
    assert server.state is ServerState.STOPPED


def test_a_stuck_connection_is_closed_at_the_deadline(server_factory):
    server = server_factory(echo, idle_timeout=5.0, read_timeout=5.0)
    client = socket.create_connection(server.address, timeout=2.0)
    try:
        assert wait_for(lambda: server.stats().active == 1)
        started = time.monotonic()
        server.stop(deadline=0.2)
        assert time.monotonic() - started < 2.0
        assert server.state is ServerState.STOPPED
        assert client.recv(1) == b""
    finally:
        client.close()


def test_install_signal_handlers_routes_to_the_shutdown_flag(server_factory):
    import signal

    server = server_factory(echo)
    previous = server.install_signal_handlers(signals=(signal.SIGUSR1,))
    try:
        signal.raise_signal(signal.SIGUSR1)
        assert server.wait(1.0) is True
    finally:
        from penguin_server import restore_signal_handlers

        restore_signal_handlers(previous)
    server.stop()
    assert server.state is ServerState.STOPPED

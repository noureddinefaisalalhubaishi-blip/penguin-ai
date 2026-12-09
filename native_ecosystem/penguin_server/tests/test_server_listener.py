"""Listener and connection: bind, accept, bounded read, bounded write."""

import socket

import pytest

from penguin_server import (
    Connection,
    Listener,
    ReadOutcome,
    ServerConfig,
)


@pytest.fixture
def listener():
    opened = Listener.open(ServerConfig(port=0))
    yield opened
    opened.close()


def connect(address):
    return socket.create_connection(address, timeout=2.0)


def test_open_binds_an_ephemeral_port(listener):
    host, port = listener.address
    assert host == "127.0.0.1"
    assert port > 0
    assert listener.closed is False


def test_accept_returns_none_when_nothing_waits(listener):
    assert listener.accept() is None


def test_accept_returns_a_connection(listener):
    client = connect(listener.address)
    try:
        connection = None
        for _ in range(200):
            connection = listener.accept()
            if connection is not None:
                break
        assert connection is not None
        assert connection.peer is not None
        assert connection.peer[0] == "127.0.0.1"
        connection.close()
    finally:
        client.close()


def test_close_is_idempotent(listener):
    listener.close()
    assert listener.closed is True
    listener.close()
    assert listener.accept() is None


def test_address_survives_close(listener):
    address = listener.address
    listener.close()
    assert listener.address == address


def test_open_refuses_a_non_config():
    with pytest.raises(TypeError):
        Listener.open({"port": 0})  # type: ignore[arg-type]


def test_open_refuses_a_port_already_taken(listener):
    with pytest.raises(OSError):
        Listener.open(ServerConfig(port=listener.address[1]))


def pair():
    left, right = socket.socketpair()
    return Connection(left, None), right


def test_read_complete_on_half_close():
    connection, peer = pair()
    try:
        peer.sendall(b"hello")
        peer.shutdown(socket.SHUT_WR)
        result = connection.read_message(max_bytes=64, idle_timeout=1.0, read_timeout=2.0)
        assert result.outcome is ReadOutcome.COMPLETE
        assert result.data == b"hello"
        assert result.ok is True
    finally:
        connection.close()
        peer.close()


def test_read_complete_on_empty_message():
    connection, peer = pair()
    try:
        peer.shutdown(socket.SHUT_WR)
        result = connection.read_message(max_bytes=64, idle_timeout=1.0, read_timeout=2.0)
        assert result.outcome is ReadOutcome.COMPLETE
        assert result.data == b""
    finally:
        connection.close()
        peer.close()


def test_read_stops_at_the_cap():
    connection, peer = pair()
    try:
        peer.sendall(b"123456789")
        result = connection.read_message(max_bytes=4, idle_timeout=1.0, read_timeout=2.0)
        assert result.outcome is ReadOutcome.TOO_LARGE
        assert result.data == b"1234"
        assert result.ok is False
    finally:
        connection.close()
        peer.close()


def test_read_accepts_exactly_the_cap():
    connection, peer = pair()
    try:
        peer.sendall(b"1234")
        peer.shutdown(socket.SHUT_WR)
        result = connection.read_message(max_bytes=4, idle_timeout=1.0, read_timeout=2.0)
        assert result.outcome is ReadOutcome.COMPLETE
        assert result.data == b"1234"
    finally:
        connection.close()
        peer.close()


def test_idle_timeout_closes_a_silent_connection():
    connection, peer = pair()
    try:
        result = connection.read_message(max_bytes=64, idle_timeout=0.1, read_timeout=2.0)
        assert result.outcome is ReadOutcome.IDLE_TIMEOUT
        assert result.data == b""
    finally:
        connection.close()
        peer.close()


def test_read_timeout_bounds_the_whole_read():
    connection, peer = pair()
    try:
        result = connection.read_message(max_bytes=64, idle_timeout=1.0, read_timeout=0.15)
        assert result.outcome is ReadOutcome.READ_TIMEOUT
    finally:
        connection.close()
        peer.close()


def test_read_refuses_a_bad_cap():
    connection, peer = pair()
    try:
        for value in (0, -1, True, "4"):
            with pytest.raises(ValueError):
                connection.read_message(
                    max_bytes=value, idle_timeout=1.0, read_timeout=2.0
                )
    finally:
        connection.close()
        peer.close()


def test_read_refuses_bad_timeouts():
    connection, peer = pair()
    try:
        with pytest.raises(ValueError):
            connection.read_message(max_bytes=4, idle_timeout=0, read_timeout=1.0)
        with pytest.raises(ValueError):
            connection.read_message(max_bytes=4, idle_timeout=1.0, read_timeout=-1)
    finally:
        connection.close()
        peer.close()


def test_send_all_writes_every_byte():
    connection, peer = pair()
    try:
        assert connection.send_all(b"abc", timeout=1.0) == 3
        assert peer.recv(3) == b"abc"
    finally:
        connection.close()
        peer.close()


def test_send_all_refuses_non_bytes():
    connection, peer = pair()
    try:
        with pytest.raises(TypeError):
            connection.send_all("text", timeout=1.0)  # type: ignore[arg-type]
    finally:
        connection.close()
        peer.close()


def test_connection_close_is_idempotent():
    connection, peer = pair()
    try:
        connection.close()
        assert connection.closed is True
        connection.close()
        assert connection.closed is True
    finally:
        peer.close()


def test_connection_works_as_a_context_manager():
    connection, peer = pair()
    try:
        with connection as held:
            assert held is connection
        assert connection.closed is True
    finally:
        peer.close()

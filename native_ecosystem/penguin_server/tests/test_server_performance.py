"""Performance smoke test: many short loopback connections stay cheap."""

import time

from server_test_helpers import exchange


def echo(data):
    return data


def test_one_thousand_sequential_connections_are_handled_quickly(server_factory):
    server = server_factory(echo, max_connections=4)
    started = time.monotonic()
    for index in range(1000):
        payload = f"n{index}".encode()
        assert exchange(server.address, payload) == payload
    elapsed = time.monotonic() - started
    assert elapsed < 10.0, f"1,000 connections took {elapsed:.2f}s"
    assert server.stats().completed == 1000

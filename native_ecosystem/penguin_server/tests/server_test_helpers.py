"""Small client helpers shared by the server tests."""

import socket
import time


def exchange(address, payload, *, half_close=True, timeout=2.0):
    """Send bytes, optionally half-close, and read until the server closes."""
    with socket.create_connection(address, timeout=timeout) as sock:
        sock.settimeout(timeout)
        if payload:
            sock.sendall(payload)
        if half_close:
            sock.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            try:
                chunk = sock.recv(65536)
            except (ConnectionResetError, socket.timeout):
                break
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)


def wait_for(predicate, timeout=3.0, interval=0.01):
    """Poll a predicate until it is true or the timeout passes."""
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()

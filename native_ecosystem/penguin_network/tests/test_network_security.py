"""Security: forbidden destinations, proxies, redirects, caps and no leaks."""

import re
from pathlib import Path

import pytest

from penguin_network import (
    Client,
    ClientConfig,
    DestinationPolicy,
    ErrorCode,
    NetworkError,
    Request,
    Stage,
)

from conftest import loopback_policy

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "penguin_network"


def resolver_for(*addresses):
    return lambda host, port: addresses


# ------------------------------------------------------ forbidden addresses


@pytest.mark.parametrize(
    "address",
    ["169.254.169.254", "fd00:ec2::254", "100.100.100.200"],
)
def test_a_metadata_address_is_refused(address):
    policy = DestinationPolicy(resolver=resolver_for(address))
    result = policy.check_url("https://metadata.example/")
    assert result.allowed is False
    assert result.error.code is ErrorCode.ADDRESS_FORBIDDEN


@pytest.mark.parametrize(
    "address", ["10.0.0.1", "192.168.1.1", "172.16.0.1", "127.0.0.1", "fd00::1"]
)
def test_a_private_or_loopback_address_is_refused(address):
    policy = DestinationPolicy(resolver=resolver_for(address))
    assert policy.check_url("https://internal.example/").allowed is False


def test_a_public_address_is_allowed():
    policy = DestinationPolicy(resolver=resolver_for("93.184.216.34"))
    assert policy.check_url("https://example.com/").allowed is True


def test_a_redirect_to_a_forbidden_host_is_refused(client, base_url):
    built = Request.build("GET", f"{base_url}/redirect?to=http://169.254.169.254/")
    assert built.request is not None
    with pytest.raises(NetworkError) as failure:
        client.follow_redirects(built.request)
    assert failure.value.code is ErrorCode.ADDRESS_FORBIDDEN
    assert failure.value.stage is Stage.POLICY


# --------------------------------------------------------------- no proxies


def test_proxy_environment_variables_are_ignored(monkeypatch, base_url, http_server):
    dead = "http://127.0.0.1:1"
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.setenv(name, dead)
        monkeypatch.setenv(name.lower(), dead)
    client = Client(ClientConfig(policy=loopback_policy(), total_timeout=5.0))
    response = client.request("GET", f"{base_url}/text")
    assert response.status == 200
    assert response.body == b"hello world"
    assert http_server.seen[-1]["target"] == "/text"


def test_the_package_never_reads_a_proxy_variable():
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "getproxies"):
            if name in text:
                offenders.append(f"{path.name}: {name}")
    assert offenders == []


# ------------------------------------------------------- no ambient secrets


def test_a_request_carries_only_the_headers_it_was_given(client, base_url, http_server):
    client.request("GET", f"{base_url}/text")
    headers = http_server.seen[-1]["headers"]
    assert "cookie" not in headers
    assert "authorization" not in headers
    assert set(headers) <= {"host", "user-agent", "accept-encoding", "connection"}


def test_a_process_cookie_is_not_picked_up(monkeypatch, client, base_url, http_server):
    monkeypatch.setenv("COOKIE", "session=secret")
    monkeypatch.setenv("AUTHORIZATION", "Bearer secret")
    client.request("GET", f"{base_url}/text")
    headers = http_server.seen[-1]["headers"]
    assert "cookie" not in headers
    assert "authorization" not in headers


# ------------------------------------------------------------ caps and time


def test_the_body_cap_is_enforced_while_reading(base_url):
    client = Client(
        ClientConfig(policy=loopback_policy(), max_body_bytes=64, total_timeout=5.0)
    )
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/big-nolength?n=100000")
    assert failure.value.code is ErrorCode.RESPONSE_TOO_LARGE


def test_the_read_timeout_is_enforced(base_url):
    client = Client(
        ClientConfig(
            policy=loopback_policy(), read_timeout=0.2, total_timeout=1.0
        )
    )
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/slow?delay=1.0")
    assert failure.value.code is ErrorCode.TIMEOUT


# ------------------------------------------------------------- no leaks


def test_a_refused_host_is_not_echoed():
    policy = DestinationPolicy(
        allowed_hosts=("api.example.com",), resolver=resolver_for("93.184.216.34")
    )
    result = policy.check_url("https://secret-host.example/")
    assert "secret-host.example" not in result.error.message
    assert "secret-host.example" not in str(result.error)


def test_a_bad_url_is_not_echoed():
    result = Request.build("GET", "https://example.com/a b")
    assert result.ok is False
    assert "a b" not in result.error.message


def test_a_bad_header_value_is_not_echoed():
    result = Request.build("GET", "https://example.com/", [("X-Test", "secret-value\r\n")])
    assert "secret-value" not in result.error.message


def test_an_error_has_one_shape():
    error = NetworkError(ErrorCode.TIMEOUT, "the response timed out", Stage.TIMEOUT)
    assert error.to_dict() == {
        "code": "timeout",
        "message": "the response timed out",
        "stage": "timeout",
    }


# ------------------------------------------------------------- source scan


def test_the_package_has_no_dynamic_execution():
    pattern = re.compile(r"(?<![\w.])(eval|exec|compile|__import__)\s*\(")
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        match = pattern.search(path.read_text(encoding="utf-8"))
        if match:
            offenders.append(f"{path.name}: {match.group(0)}")
    assert offenders == []


def test_the_package_uses_no_forbidden_client():
    forbidden = (
        "urllib.request",
        "requests",
        "httpx",
        "aiohttp",
        "penguin_api",
        "penguin_validator",
        "penguin_server",
    )
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not (stripped.startswith("import ") or stripped.startswith("from ")):
                continue
            for name in forbidden:
                if name in stripped:
                    offenders.append(f"{path.name}: {stripped}")
    assert offenders == []


def test_the_package_does_not_log():
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "import logging" in text or "logging." in text:
            offenders.append(path.name)
    assert offenders == []


def test_the_package_does_not_read_the_environment():
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "os.environ" in text or "getenv" in text:
            offenders.append(path.name)
    assert offenders == []

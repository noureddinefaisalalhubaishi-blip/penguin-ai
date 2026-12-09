"""Integration: a real loopback HTTP server, a real client, real bytes."""

import pytest

from penguin_network import (
    Client,
    ClientConfig,
    ErrorCode,
    NetworkError,
    Request,
    Stage,
)

from conftest import free_port, loopback_policy


def test_a_simple_get(client, base_url, http_server):
    response = client.request("GET", f"{base_url}/text")
    assert response.status == 200
    assert response.ok is True
    assert response.body == b"hello world"
    assert response.text == "hello world"
    assert response.content_type == "text/plain"
    assert response.url == f"{base_url}/text"
    assert http_server.seen[-1]["method"] == "GET"
    assert http_server.seen[-1]["target"] == "/text"


def test_a_post_body_reaches_the_server(client, base_url, http_server):
    response = client.request("POST", f"{base_url}/echo", body=b"payload")
    assert response.status == 200
    assert response.body == b"payload"
    assert http_server.seen[-1]["method"] == "POST"
    assert http_server.seen[-1]["body"] == b"payload"


def test_the_client_sends_host_and_user_agent(client, base_url, http_server):
    client.request("GET", f"{base_url}/text")
    headers = http_server.seen[-1]["headers"]
    assert headers["host"] == base_url.split("//")[1]
    assert headers["user-agent"].startswith("penguin-network/")


def test_the_client_sends_content_length_for_a_body(client, base_url, http_server):
    client.request("POST", f"{base_url}/echo", body=b"12345")
    assert http_server.seen[-1]["headers"]["content-length"] == "5"


def test_a_given_header_is_sent_unchanged(client, base_url, http_server):
    client.request("GET", f"{base_url}/text", headers=[("X-Custom", "value")])
    assert http_server.seen[-1]["headers"]["x-custom"] == "value"


def test_duplicate_response_headers_are_kept(client, base_url):
    response = client.request("GET", f"{base_url}/dup")
    assert response.headers.get_all("x-tag") == ("one", "two")


def test_a_404_is_returned_as_data(client, base_url):
    response = client.request("GET", f"{base_url}/missing")
    assert response.status == 404
    assert response.ok is False
    assert response.body == b"not found"


def test_a_redirect_is_returned_as_data(client, base_url):
    response = client.request("GET", f"{base_url}/redirect?to=/text")
    assert response.status == 302
    assert response.header("location") == "/text"


def test_a_body_without_content_length_is_read_to_the_end(client, base_url):
    response = client.request("GET", f"{base_url}/big-nolength?n=50")
    assert response.status == 200
    assert len(response.body) == 50


def test_a_non_utf8_body_does_not_raise(client, base_url):
    response = client.request("GET", f"{base_url}/nonutf8")
    assert response.status == 200
    assert isinstance(response.text, str)


def test_a_latin1_body_is_decoded_with_its_charset(client, base_url):
    response = client.request("GET", f"{base_url}/latin1")
    assert response.text == "café"


def test_send_accepts_a_built_request(client, base_url):
    built = Request.build("GET", f"{base_url}/text")
    assert built.request is not None
    assert client.send(built.request).body == b"hello world"


def test_send_refuses_a_non_request(client):
    with pytest.raises(TypeError):
        client.send("GET / HTTP/1.1")  # type: ignore[arg-type]


# ---------------------------------------------------------------- redirects


def test_follow_redirects_reaches_the_target(client, base_url):
    built = Request.build("GET", f"{base_url}/redirect?to=/text")
    assert built.request is not None
    response = client.follow_redirects(built.request)
    assert response.status == 200
    assert response.body == b"hello world"


def test_follow_redirects_returns_a_non_redirect_immediately(client, base_url):
    built = Request.build("GET", f"{base_url}/text")
    assert built.request is not None
    assert client.follow_redirects(built.request).status == 200


def test_a_303_turns_the_request_into_a_get(client, base_url, http_server):
    built = Request.build("POST", f"{base_url}/redirect303?to=/echo", body=b"drop me")
    assert built.request is not None
    response = client.follow_redirects(built.request)
    assert response.status == 200
    assert http_server.seen[-1]["method"] == "GET"
    assert http_server.seen[-1]["body"] == b""


def test_a_redirect_loop_is_stopped(client, base_url):
    built = Request.build("GET", f"{base_url}/loop")
    assert built.request is not None
    with pytest.raises(NetworkError) as failure:
        client.follow_redirects(built.request, max_redirects=3)
    assert failure.value.code is ErrorCode.TOO_MANY_REDIRECTS


def test_a_redirect_without_a_location_is_refused(client, base_url):
    built = Request.build("GET", f"{base_url}/nolocation")
    assert built.request is not None
    with pytest.raises(NetworkError) as failure:
        client.follow_redirects(built.request)
    assert failure.value.code is ErrorCode.REDIRECT_WITHOUT_LOCATION


def test_a_redirect_to_a_forbidden_host_is_refused(client, base_url):
    built = Request.build("GET", f"{base_url}/redirect?to=http://10.0.0.1/")
    assert built.request is not None
    with pytest.raises(NetworkError) as failure:
        client.follow_redirects(built.request)
    assert failure.value.code is ErrorCode.ADDRESS_FORBIDDEN
    assert failure.value.stage is Stage.POLICY


def test_follow_redirects_refuses_a_bad_limit(client, base_url):
    built = Request.build("GET", f"{base_url}/text")
    assert built.request is not None
    for value in (-1, True, "2", 99):
        with pytest.raises(ValueError):
            client.follow_redirects(built.request, max_redirects=value)


# ------------------------------------------------------------ bad responses


def test_a_bad_status_line_is_refused(client, base_url):
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/badstatus")
    assert failure.value.code is ErrorCode.MALFORMED_RESPONSE
    assert failure.value.stage is Stage.PROTOCOL


def test_a_truncated_body_is_refused(client, base_url):
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/truncated")
    assert failure.value.code is ErrorCode.TRUNCATED_BODY


# ------------------------------------------------------------------- limits


def test_a_declared_body_over_the_cap_is_refused_before_reading(base_url):
    client = Client(
        ClientConfig(policy=loopback_policy(), max_body_bytes=100, total_timeout=5.0)
    )
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/big?n=1000")
    assert failure.value.code is ErrorCode.RESPONSE_TOO_LARGE
    assert failure.value.stage is Stage.SIZE


def test_an_undeclared_body_over_the_cap_is_cut_off_while_reading(base_url):
    client = Client(
        ClientConfig(policy=loopback_policy(), max_body_bytes=100, total_timeout=5.0)
    )
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/big-nolength?n=100000")
    assert failure.value.code is ErrorCode.RESPONSE_TOO_LARGE


def test_a_body_exactly_at_the_cap_is_accepted(base_url):
    client = Client(
        ClientConfig(policy=loopback_policy(), max_body_bytes=100, total_timeout=5.0)
    )
    response = client.request("GET", f"{base_url}/big?n=100")
    assert len(response.body) == 100


def test_a_slow_response_times_out(base_url):
    client = Client(
        ClientConfig(
            policy=loopback_policy(),
            connect_timeout=1.0,
            read_timeout=0.2,
            total_timeout=1.0,
        )
    )
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"{base_url}/slow?delay=1.0")
    assert failure.value.code is ErrorCode.TIMEOUT
    assert failure.value.stage is Stage.TIMEOUT


def test_a_closed_port_is_a_connect_failure(base_url):
    client = Client(ClientConfig(policy=loopback_policy(), connect_timeout=1.0))
    with pytest.raises(NetworkError) as failure:
        client.request("GET", f"http://127.0.0.1:{free_port()}/text")
    assert failure.value.code is ErrorCode.CONNECT_FAILED
    assert failure.value.stage is Stage.CONNECT


# ------------------------------------------------------------------ config


def test_config_defaults_are_https_only():
    config = ClientConfig()
    assert config.policy.schemes == ("https",)
    assert config.max_body_bytes > 0
    assert config.max_redirects >= 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("connect_timeout", 0),
        ("connect_timeout", -1),
        ("read_timeout", 0),
        ("total_timeout", float("inf")),
        ("max_body_bytes", 0),
        ("max_body_bytes", 10**9),
        ("max_redirects", -1),
        ("max_redirects", 99),
        ("user_agent", ""),
        ("policy", "narrow"),
    ],
)
def test_a_bad_config_is_refused(field, value):
    with pytest.raises(ValueError):
        ClientConfig(**{field: value})


def test_client_refuses_a_non_config():
    with pytest.raises(TypeError):
        Client({"policy": None})  # type: ignore[arg-type]

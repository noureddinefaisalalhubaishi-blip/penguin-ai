"""Destination policy: schemes, hosts, and every resolved address."""

import pytest

from penguin_network import (
    METADATA_ADDRESSES,
    DestinationPolicy,
    ErrorCode,
    NetworkError,
    Stage,
    classify_address,
)


def resolver_for(*addresses):
    return lambda host, port: addresses


PUBLIC = resolver_for("93.184.216.34")


def policy(**overrides):
    settings = {"resolver": PUBLIC}
    settings.update(overrides)
    return DestinationPolicy(**settings)


def check(url, **overrides):
    return policy(**overrides).check_url(url)


# ------------------------------------------------------------------ schemes


def test_the_default_policy_allows_https_only():
    assert DestinationPolicy().schemes == ("https",)
    assert check("https://example.com/").allowed is True
    refused = check("http://example.com/")
    assert refused.allowed is False
    assert refused.error.code is ErrorCode.INVALID_SCHEME


def test_http_is_opt_in():
    assert check("http://example.com/", schemes=("http",)).allowed is True


def test_a_policy_needs_at_least_one_scheme():
    with pytest.raises(ValueError):
        DestinationPolicy(schemes=())


@pytest.mark.parametrize("scheme", ["ftp", "file", "gopher", "ws"])
def test_an_unknown_scheme_is_refused(scheme):
    with pytest.raises(ValueError):
        DestinationPolicy(schemes=(scheme,))


# --------------------------------------------------------------- host rules


def test_an_empty_allow_list_means_any_host():
    assert policy().host_allowed("anything.example") is True


def test_an_exact_host_pattern():
    narrowed = policy(allowed_hosts=("api.example.com",))
    assert narrowed.host_allowed("api.example.com") is True
    assert narrowed.host_allowed("API.EXAMPLE.COM") is True
    assert narrowed.host_allowed("other.example.com") is False
    assert check("https://other.example.com/", allowed_hosts=("api.example.com",)).error.code is ErrorCode.HOST_NOT_ALLOWED


def test_a_wildcard_host_pattern():
    narrowed = policy(allowed_hosts=("*.example.com",))
    assert narrowed.host_allowed("api.example.com") is True
    assert narrowed.host_allowed("deep.api.example.com") is True
    assert narrowed.host_allowed("example.com") is False
    assert narrowed.host_allowed("badexample.com") is False


@pytest.mark.parametrize("pattern", ["", "a b", "**.example.com", "api.*.com"])
def test_a_bad_host_pattern_is_refused(pattern):
    with pytest.raises(ValueError):
        DestinationPolicy(allowed_hosts=(pattern,))


# ------------------------------------------------------------ address kinds


@pytest.mark.parametrize(
    "address,kind",
    [
        ("93.184.216.34", "public"),
        ("127.0.0.1", "loopback"),
        ("127.1.2.3", "loopback"),
        ("::1", "loopback"),
        ("10.0.0.1", "private"),
        ("192.168.1.1", "private"),
        ("172.16.0.1", "private"),
        ("169.254.1.1", "link_local"),
        ("fe80::1", "link_local"),
        ("fd00::1", "unique_local"),
        ("fc00::1", "unique_local"),
        ("169.254.169.254", "metadata"),
        ("fd00:ec2::254", "metadata"),
        ("100.100.100.200", "metadata"),
        ("0.0.0.0", "unspecified"),
        ("224.0.0.1", "multicast"),
        ("not-an-address", "invalid"),
        ("", "invalid"),
        (None, "invalid"),
    ],
)
def test_classify_address(address, kind):
    assert classify_address(address) == kind


def test_every_metadata_address_is_classified_as_metadata():
    for address in METADATA_ADDRESSES:
        assert classify_address(address) == "metadata"


# --------------------------------------------------------- default refusals


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.1.1", "fd00::1", "169.254.169.254"],
)
def test_a_forbidden_address_is_refused_by_default(address):
    result = check("https://example.com/", resolver=resolver_for(address))
    assert result.allowed is False
    assert result.error.code is ErrorCode.ADDRESS_FORBIDDEN
    assert result.error.stage is Stage.POLICY


def test_every_resolved_address_is_checked():
    result = check(
        "https://example.com/",
        resolver=resolver_for("93.184.216.34", "127.0.0.1"),
    )
    assert result.allowed is False
    assert result.error.code is ErrorCode.ADDRESS_FORBIDDEN


def test_a_public_address_is_allowed():
    result = check("https://example.com/")
    assert result.allowed is True
    assert result.addresses == ("93.184.216.34",)
    assert result.error is None


@pytest.mark.parametrize(
    "flag,address",
    [
        ("allow_loopback", "127.0.0.1"),
        ("allow_private", "10.0.0.1"),
        ("allow_link_local", "169.254.1.1"),
        ("allow_unique_local", "fd00::1"),
        ("allow_metadata", "169.254.169.254"),
    ],
)
def test_each_flag_allows_its_own_kind(flag, address):
    assert check("https://example.com/", resolver=resolver_for(address)).allowed is False
    assert (
        check("https://example.com/", resolver=resolver_for(address), **{flag: True}).allowed
        is True
    )


def test_metadata_is_not_unlocked_by_the_link_local_flag():
    result = check(
        "https://example.com/",
        resolver=resolver_for("169.254.169.254"),
        allow_link_local=True,
    )
    assert result.allowed is False


def test_an_unspecified_or_multicast_address_is_never_allowed():
    for address in ("0.0.0.0", "224.0.0.1", "::"):
        result = check(
            "https://example.com/",
            resolver=resolver_for(address),
            allow_loopback=True,
            allow_private=True,
            allow_link_local=True,
            allow_unique_local=True,
            allow_metadata=True,
        )
        assert result.allowed is False


# ------------------------------------------------------------- IP literals


def test_an_ip_literal_needs_its_own_flag():
    refused = check("https://93.184.216.34/")
    assert refused.allowed is False
    assert refused.error.code is ErrorCode.ADDRESS_FORBIDDEN
    allowed = check("https://93.184.216.34/", allow_ip_literals=True)
    assert allowed.allowed is True


def test_an_ip_literal_is_still_checked_as_an_address():
    result = check("https://127.0.0.1/", allow_ip_literals=True)
    assert result.allowed is False
    assert result.error.code is ErrorCode.ADDRESS_FORBIDDEN


# ---------------------------------------------------------------- resolving


def test_a_resolution_failure_is_reported():
    def broken(host, port):
        raise OSError("no such host")

    result = check("https://example.com/", resolver=broken)
    assert result.allowed is False
    assert result.error.code is ErrorCode.RESOLVE_FAILED
    assert result.error.stage is Stage.CONNECT


def test_an_empty_resolution_is_reported():
    result = check("https://example.com/", resolver=resolver_for())
    assert result.error.code is ErrorCode.RESOLVE_FAILED


# ------------------------------------------------------------------ refusals


@pytest.mark.parametrize(
    "url",
    ["ftp://example.com/", "example.com", "", "https://", "https://user:pw@example.com/"],
)
def test_a_bad_url_is_refused_with_a_policy_stage(url):
    result = check(url)
    assert result.allowed is False
    assert result.error.stage is Stage.POLICY


def test_require_raises_the_same_error():
    with pytest.raises(NetworkError) as failure:
        policy().require("http://example.com/")
    assert failure.value.code is ErrorCode.INVALID_SCHEME


def test_require_returns_the_result_when_allowed():
    result = policy().require("https://example.com/")
    assert result.allowed is True
    assert result.parsed.host == "example.com"


def test_a_refusal_does_not_echo_the_host():
    result = check("https://secret-host.example/", allowed_hosts=("api.example.com",))
    assert "secret-host.example" not in result.error.message
    assert "secret-host.example" not in str(result.error)


def test_policy_flags_must_be_booleans():
    with pytest.raises(ValueError):
        DestinationPolicy(allow_loopback="yes")

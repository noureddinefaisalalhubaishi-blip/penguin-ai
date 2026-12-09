"""The destination policy: what this layer is allowed to talk to.

The policy is checked before a socket exists, and it is checked on the resolved
addresses, not only on the name. A name that resolves to a loopback, private,
link-local, unique-local or metadata address is refused unless the policy says
otherwise, because a name is a claim and an address is a fact.

The default policy is narrow on purpose: ``https`` only, any host that resolves
to a public address, no IP literals, no loopback, no private ranges.
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass, field
from typing import Callable, Sequence

from .errors import ErrorCode, NetworkError, Stage
from .request import ParsedURL, parse_url

METADATA_ADDRESSES = frozenset(
    {
        "169.254.169.254",  # AWS, GCP, Azure, OpenStack
        "fd00:ec2::254",  # AWS IPv6 metadata
        "100.100.100.200",  # Alibaba Cloud
    }
)

ALLOWED_SCHEMES = ("http", "https")

Resolver = Callable[[str, int], Sequence[str]]


def classify_address(value: object) -> str:
    """Name the kind of address, or ``invalid`` when it is not one."""
    try:
        address = ipaddress.ip_address(value)  # type: ignore[arg-type]
    except ValueError:
        return "invalid"
    if str(address) in METADATA_ADDRESSES:
        return "metadata"
    if address.is_loopback:
        return "loopback"
    if address.is_unspecified:
        return "unspecified"
    if address.is_link_local:
        return "link_local"
    if address.version == 6 and address in ipaddress.ip_network("fc00::/7"):
        return "unique_local"
    if address.is_private:
        return "private"
    if address.is_multicast:
        return "multicast"
    if address.is_reserved:
        return "reserved"
    return "public"


def default_resolver(host: str, port: int) -> Sequence[str]:
    """Resolve a host to every address it names. The only DNS call here."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    seen: list[str] = []
    for info in infos:
        address = str(info[4][0])
        if address not in seen:
            seen.append(address)
    return tuple(seen)


@dataclass(frozen=True)
class DestinationPolicy:
    """Which destinations a client may reach."""

    schemes: tuple[str, ...] = ("https",)
    allowed_hosts: tuple[str, ...] = ()
    allow_loopback: bool = False
    allow_private: bool = False
    allow_link_local: bool = False
    allow_unique_local: bool = False
    allow_metadata: bool = False
    allow_ip_literals: bool = False
    resolver: Resolver | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        schemes = tuple(str(item).lower() for item in self.schemes)
        if not schemes:
            raise ValueError("at least one scheme must be allowed")
        for scheme in schemes:
            if scheme not in ALLOWED_SCHEMES:
                raise ValueError("a scheme must be http or https")
        object.__setattr__(self, "schemes", schemes)
        hosts = tuple(str(item).lower() for item in self.allowed_hosts)
        for pattern in hosts:
            if not pattern or any(char.isspace() for char in pattern):
                raise ValueError("a host pattern must be text without spaces")
            if pattern.count("*") > 1 or ("*" in pattern and not pattern.startswith("*.")):
                raise ValueError("a host pattern may only start with '*.'")
        object.__setattr__(self, "allowed_hosts", hosts)
        for name in (
            "allow_loopback",
            "allow_private",
            "allow_link_local",
            "allow_unique_local",
            "allow_metadata",
            "allow_ip_literals",
        ):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be a boolean")

    # ------------------------------------------------------------- host rules

    def host_allowed(self, host: str) -> bool:
        """True when the host matches the allow-list, or the list is empty."""
        if not self.allowed_hosts:
            return True
        name = host.lower().rstrip(".")
        for pattern in self.allowed_hosts:
            if pattern == name:
                return True
            if pattern.startswith("*.") and name.endswith(pattern[1:]):
                return True
        return False

    def address_allowed(self, address: str) -> bool:
        """True when one resolved address is inside the policy."""
        kind = classify_address(address)
        if kind == "public":
            return True
        if kind == "loopback":
            return self.allow_loopback
        if kind == "private":
            return self.allow_private
        if kind == "link_local":
            return self.allow_link_local
        if kind == "unique_local":
            return self.allow_unique_local
        if kind == "metadata":
            return self.allow_metadata
        return False

    # ------------------------------------------------------------ full check

    def check_url(self, url: object) -> "PolicyResult":
        """Check a URL and every address its host resolves to."""
        try:
            parsed = parse_url(url)
        except NetworkError as failure:
            return PolicyResult(allowed=False, parsed=None, addresses=(), error=failure)

        if parsed.scheme not in self.schemes:
            return PolicyResult(
                allowed=False,
                parsed=parsed,
                addresses=(),
                error=NetworkError(
                    ErrorCode.INVALID_SCHEME,
                    "the scheme is not allowed by the policy",
                    Stage.POLICY,
                ),
            )
        if not self.host_allowed(parsed.host):
            return PolicyResult(
                allowed=False,
                parsed=parsed,
                addresses=(),
                error=NetworkError(
                    ErrorCode.HOST_NOT_ALLOWED,
                    "the host is not allowed by the policy",
                    Stage.POLICY,
                ),
            )
        if parsed.is_ip_literal:
            if not self.allow_ip_literals:
                return PolicyResult(
                    allowed=False,
                    parsed=parsed,
                    addresses=(parsed.host,),
                    error=NetworkError(
                        ErrorCode.ADDRESS_FORBIDDEN,
                        "an IP literal destination is not allowed by the policy",
                        Stage.POLICY,
                    ),
                )
            addresses: tuple[str, ...] = (parsed.host,)
        else:
            resolver = self.resolver or default_resolver
            try:
                addresses = tuple(resolver(parsed.host, parsed.port))
            except (OSError, UnicodeError):
                return PolicyResult(
                    allowed=False,
                    parsed=parsed,
                    addresses=(),
                    error=NetworkError(
                        ErrorCode.RESOLVE_FAILED,
                        "the host could not be resolved",
                        Stage.CONNECT,
                    ),
                )
            if not addresses:
                return PolicyResult(
                    allowed=False,
                    parsed=parsed,
                    addresses=(),
                    error=NetworkError(
                        ErrorCode.RESOLVE_FAILED,
                        "the host resolved to no address",
                        Stage.CONNECT,
                    ),
                )
        for address in addresses:
            if not self.address_allowed(address):
                return PolicyResult(
                    allowed=False,
                    parsed=parsed,
                    addresses=addresses,
                    error=NetworkError(
                        ErrorCode.ADDRESS_FORBIDDEN,
                        "the host resolves to an address the policy refuses",
                        Stage.POLICY,
                    ),
                )
        return PolicyResult(
            allowed=True, parsed=parsed, addresses=addresses, error=None
        )

    def require(self, url: object) -> "PolicyResult":
        """Check a URL and raise :class:`NetworkError` when it is refused."""
        result = self.check_url(url)
        if result.error is not None:
            raise result.error
        return result


@dataclass(frozen=True)
class PolicyResult:
    """A policy check either allowed a destination or named the refusal."""

    allowed: bool
    parsed: ParsedURL | None
    addresses: tuple[str, ...]
    error: NetworkError | None

    @property
    def ok(self) -> bool:
        return self.allowed

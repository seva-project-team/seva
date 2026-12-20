"""Checks for a custom (OpenAI-compatible) AI provider an NGO admin describes (ADR-027).

An admin types a name, a base URL, the header that carries the key, model IDs and what the models
can do. Before anything is saved we make sure the URL can't be used to reach Seva's own network
(server-side request forgery, "SSRF"): think of it as checking that a courier address is a real
shop on an approved street, not the back door of our own office.

Rules:
- https only, default port, no user:password@ in the URL, no IP address literals.
- The host must be on the platform's allowlist (exact host or a subdomain of an entry).
- Every address the host resolves to must be public internet. Private, loopback, link-local
  (cloud metadata at 169.254.169.254), multicast and reserved ranges are refused.

The adapter that will call these endpoints must resolve once, check, and connect to that same
checked address with redirects off, so DNS can't be switched between check and call. Until that
adapter passes platform review, saved custom providers stay "Requires setup" and are never called.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

CAPABILITIES = ("chat", "tools", "json", "vision", "translation", "speech")
_HEADER = re.compile(r"^[A-Za-z][A-Za-z0-9-]{1,40}$")
_FORBIDDEN_HEADERS = {"host", "cookie", "content-length", "content-type", "transfer-encoding", "connection",
                      "proxy-authorization", "forwarded", "x-forwarded-for", "x-forwarded-host"}
_MODEL = re.compile(r"^[A-Za-z0-9._:/@-]{1,100}$")
MAX_MODELS = 20

Resolver = Callable[[str], Iterable[str]]


class EndpointRefused(ValueError):
    """The URL or definition is not safe or not allowed. The message is shown to the admin."""


def system_resolver(host: str) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
    except socket.gaierror as e:
        raise EndpointRefused(f"{host} could not be found.") from e


def host_allowed(host: str, allowlist: Iterable[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == a or host.endswith("." + a) for a in allowlist)


def address_is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def check_base_url(url: str, allowlist: Iterable[str], resolve: Resolver = system_resolver) -> str:
    """Return the cleaned base URL, or raise EndpointRefused with a reason an admin can act on."""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise EndpointRefused("The address must start with https://.")
    if parts.username or parts.password or "@" in parts.netloc:
        raise EndpointRefused("Put the key in the key field, not in the address.")
    if parts.query or parts.fragment:
        raise EndpointRefused("The address must not have ?query or #fragment parts.")
    try:
        port = parts.port
    except ValueError as e:
        raise EndpointRefused("The port in the address is not valid.") from e
    if port not in (None, 443):
        raise EndpointRefused("Only the standard https port (443) is allowed.")
    host = (parts.hostname or "").lower()
    if not host:
        raise EndpointRefused("The address has no host name.")
    if _is_ip_literal(host):
        raise EndpointRefused("Use the provider's host name, not an IP address.")
    allow = tuple(allowlist)
    if not host_allowed(host, allow):
        raise EndpointRefused(f"{host} is not on the platform's list of approved AI hosts. "
                              "Ask the platform reviewer to add it.")
    addrs = list(resolve(host))
    if not addrs:
        raise EndpointRefused(f"{host} could not be found.")
    bad = [a for a in addrs if not address_is_public(a)]
    if bad:
        raise EndpointRefused(f"{host} points to a private or reserved network address, which is not allowed.")
    path = parts.path.rstrip("/")
    return f"https://{host}{path}"


@dataclass(frozen=True)
class CustomProviderSpec:
    name: str
    base_url: str
    auth_header: str
    models: tuple[str, ...]
    capabilities: tuple[str, ...]


def check_spec(name: str, base_url: str, auth_header: str, models: Iterable[str], capabilities: Iterable[str],
               allowlist: Iterable[str], resolve: Resolver = system_resolver) -> CustomProviderSpec:
    name = (name or "").strip()
    if not 2 <= len(name) <= 60:
        raise EndpointRefused("Give the provider a name of 2 to 60 characters.")
    header = (auth_header or "").strip()
    if not _HEADER.match(header) or header.lower() in _FORBIDDEN_HEADERS:
        raise EndpointRefused("The key header must be a plain header name such as Authorization or x-api-key.")
    ms = tuple(dict.fromkeys(m.strip() for m in models if m and m.strip()))
    if not ms:
        raise EndpointRefused("List at least one model ID.")
    if len(ms) > MAX_MODELS:
        raise EndpointRefused(f"List at most {MAX_MODELS} model IDs.")
    if not all(_MODEL.match(m) for m in ms):
        raise EndpointRefused("Model IDs may use letters, digits and . _ : / @ - only.")
    caps = tuple(dict.fromkeys(capabilities))
    unknown = [c for c in caps if c not in CAPABILITIES]
    if unknown:
        raise EndpointRefused(f"Unknown capability: {', '.join(unknown)}.")
    if not caps:
        raise EndpointRefused("Pick at least one thing the models can do.")
    url = check_base_url(base_url, allowlist, resolve)
    return CustomProviderSpec(name, url, header, ms, caps)

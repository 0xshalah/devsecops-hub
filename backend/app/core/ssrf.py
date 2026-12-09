from collections.abc import Callable
from dataclasses import dataclass
import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.core.tracing import http_client_span

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
ResolverFn = Callable[[str, int], list[str]]

_IPV4_PART_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")

PERMANENTLY_BLOCKED_NETWORKS: tuple[IPNetwork, ...] = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::/128"),
)


class SSRFBlockedError(ValueError):
    pass


@dataclass(frozen=True)
class ValidatedTarget:
    original_url: str
    scheme: str
    hostname: str
    pinned_ip: str
    port: int
    path_and_query: str

    @property
    def pinned_url(self) -> str:
        host_part = f"[{self.pinned_ip}]" if ":" in self.pinned_ip else self.pinned_ip
        return f"{self.scheme}://{host_part}:{self.port}{self.path_and_query}"

    @property
    def host_header(self) -> str:
        default_port = 443 if self.scheme == "https" else 80
        return self.hostname if self.port == default_port else f"{self.hostname}:{self.port}"


def _normalize_ip(raw_ip: str) -> IPAddress:
    ip = ipaddress.ip_address(raw_ip)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _parse_ipv4_number(part: str) -> int:
    """Parse one inet_aton component: decimal, 0x-hex, or leading-zero octal."""
    if not _IPV4_PART_RE.match(part):
        raise ValueError(f"Not a numeric IPv4 component: {part!r}")
    if part.lower().startswith("0x"):
        return int(part, 16)
    if len(part) > 1 and part.startswith("0"):
        # inet_aton treats a leading zero as octal: 0251 == 169, 0376 == 254
        return int(part, 8)
    return int(part, 10)


def _try_parse_obfuscated_ip(hostname: str) -> IPAddress | None:
    """Detect literal and inet_aton-obfuscated IPv4 hosts (decimal, hex, octal)."""
    clean = hostname.strip().strip("[]")
    try:
        return _normalize_ip(clean)
    except ValueError:
        pass
    # inet_aton accepts 1-4 numeric components: 2852039166, 0xa9fea9fe,
    # 169.254.169.254, 0251.0376.0251.0376, 0xa9fe.0xa9fe, 169.254.43518, ...
    parts = clean.split(".")
    if not 1 <= len(parts) <= 4 or not all(parts):
        return None
    widths_by_count = {1: (32,), 2: (8, 24), 3: (8, 8, 16), 4: (8, 8, 8, 8)}
    widths = widths_by_count[len(parts)]
    try:
        numbers = [_parse_ipv4_number(p) for p in parts]
    except ValueError:
        return None
    if any(n >= (1 << w) for n, w in zip(numbers, widths)):
        return None
    value = 0
    for n, w in zip(numbers, widths):
        value = (value << w) | n
    try:
        return ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        return None


def _is_permanently_blocked(ip: IPAddress) -> bool:
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        return True
    return any(ip in net for net in PERMANENTLY_BLOCKED_NETWORKS)


def _parse_allowlist(entries: list[str]) -> tuple[set[str], list[IPNetwork]]:
    hosts: set[str] = set()
    nets: list[IPNetwork] = []
    for entry in entries:
        item = entry.strip().lower()
        if not item:
            continue
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
            continue
        except ValueError:
            pass
        hosts.add(item)
        if ":" in item and not item.startswith("["):
            host_only = item.rsplit(":", 1)[0]
            if host_only:
                hosts.add(host_only)
    return hosts, nets


def _default_resolver(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        ip_str = str(info[4][0])
        if ip_str not in ips:
            ips.append(ip_str)
    return ips


def validate_connector_url(
    url: str,
    *,
    allow_private_hosts: list[str] | None = None,
    allow_http: bool = False,
    resolver: ResolverFn = _default_resolver,
) -> ValidatedTarget:
    parsed = urlparse(url)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme not in allowed_schemes:
        raise SSRFBlockedError(f"Disallowed scheme: {parsed.scheme or 'empty'}")
    if not parsed.hostname:
        raise SSRFBlockedError("URL missing hostname")

    hostname = parsed.hostname.lower()
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    allowed_hosts, allowed_nets = _parse_allowlist(allow_private_hosts or [])
    host_with_port = f"{hostname}:{port}"

    literal_ip = _try_parse_obfuscated_ip(hostname)
    if literal_ip is not None:
        resolved = [str(literal_ip)]
    else:
        resolved = resolver(hostname, port)
        if not resolved:
            raise SSRFBlockedError(f"DNS resolution returned no addresses for {hostname}")

    validated_ips: list[IPAddress] = []
    for raw_ip in resolved:
        ip = _normalize_ip(raw_ip)
        if _is_permanently_blocked(ip):
            raise SSRFBlockedError(f"Permanently blocked metadata/link-local IP: {ip}")
        if ip.is_private or ip.is_loopback or ip.is_reserved:
            in_allowlist = (
                hostname in allowed_hosts
                or host_with_port in allowed_hosts
                or any(ip in net for net in allowed_nets)
            )
            if not in_allowlist:
                raise SSRFBlockedError(f"Private/internal IP blocked by SSRF policy: {ip}")
        validated_ips.append(ip)

    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    return ValidatedTarget(
        original_url=url,
        scheme=parsed.scheme,
        hostname=hostname,
        pinned_ip=str(validated_ips[0]),
        port=port,
        path_and_query=path,
    )


def validate_jenkins_queue_redirect(base_url: str, location: str | None) -> str | None:
    """Allow a Jenkins 302/303 Location only when it stays on the exact same origin and targets /queue/item/."""
    raw = (location or "").strip()
    if not raw:
        return None
    base = urlparse(base_url)
    resolved = urljoin(base_url.rstrip("/") + "/", raw)
    target = urlparse(resolved)
    if not base.hostname or not target.hostname:
        return None
    base_port = base.port or (443 if base.scheme == "https" else 80)
    target_port = target.port or (443 if target.scheme == "https" else 80)
    if (
        target.scheme.lower() != base.scheme.lower()
        or target.hostname.lower() != base.hostname.lower()
        or target_port != base_port
    ):
        return None
    if not target.path.startswith("/queue/item/"):
        return None
    return resolved


async def safe_request(
    method: str,
    url: str,
    *,
    allow_private_hosts: list[str] | None = None,
    allow_http: bool = False,
    allow_3xx_response: bool = False,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
    resolver: ResolverFn = _default_resolver,
    client: httpx.AsyncClient | None = None,
    **kwargs: Any,
) -> httpx.Response:
    target = validate_connector_url(
        url, allow_private_hosts=allow_private_hosts, allow_http=allow_http, resolver=resolver
    )
    req_headers = {**(headers or {}), "Host": target.host_header}
    extensions = dict(kwargs.pop("extensions", None) or {})
    if target.scheme == "https":
        extensions["sni_hostname"] = target.hostname
    with http_client_span(method=method, peer_name=target.hostname) as span_attrs:
        if client is not None:
            # Shared client: the caller needs the same cookie jar across calls (e.g. a Jenkins CSRF crumb
            # is bound to the session that requested it). URL validation still runs on every call.
            resp = await client.request(
                method, target.pinned_url, headers=req_headers, extensions=extensions, **kwargs
            )
        else:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as own_client:
                resp = await own_client.request(
                    method, target.pinned_url, headers=req_headers, extensions=extensions, **kwargs
                )
        span_attrs["http.status_code"] = resp.status_code
        if 300 <= resp.status_code < 400 and not allow_3xx_response:
            raise SSRFBlockedError(f"Redirect blocked by SSRF policy (HTTP {resp.status_code})")
        return resp

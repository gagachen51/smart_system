"""SSRF guard for user-configured model provider URLs."""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlsplit

from ...core.errors import ValidationFailed

LOCAL_ALLOW_ENV = "SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL"
_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
)


def allow_local_model_url() -> bool:
    return os.getenv(LOCAL_ALLOW_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, *, allow_local: bool) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if any(ip in network for network in _METADATA_NETWORKS):
        return True
    if allow_local:
        return False
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def validate_model_url(url: str) -> str:
    """Validate/normalize a model endpoint URL; raise ValidationFailed if unsafe.

    Returns ``scheme://host[:port]/path`` without userinfo, query or fragment.
    DNS lookup failures are allowed (an unresolvable host cannot reach internal
    services); DNS rebinding is outside this lightweight check.
    """

    text = str(url or "").strip()
    parts = urlsplit(text)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValidationFailed("URL must start with http:// or https://")
    if parts.username is not None or parts.password is not None:
        raise ValidationFailed("Embedded credentials in URL are not allowed")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValidationFailed("Invalid URL port") from exc
    host = parts.hostname.strip("[]")
    allow_local = allow_local_model_url()
    if host.lower() == "localhost" or host.lower().endswith(".localhost"):
        if not allow_local:
            raise ValidationFailed("Local model URLs are disabled")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, port or None)
        except OSError:
            infos = []
        for info in infos:
            try:
                resolved = ipaddress.ip_address(info[4][0])
            except ValueError:
                continue
            if _is_blocked_ip(resolved, allow_local=allow_local):
                raise ValidationFailed("Model URL resolves to a blocked network address")
    else:
        if _is_blocked_ip(address, allow_local=allow_local):
            raise ValidationFailed("Model URL points to a blocked network address")
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc += f":{port}"
    return f"{parts.scheme.lower()}://{netloc}{parts.path.rstrip('/')}"

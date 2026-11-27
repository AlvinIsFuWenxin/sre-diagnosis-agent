"""Shared by the Ollama embedder and chat client: plain HTTP, loopback only."""

import ipaddress
import json
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

Post = Callable[[str, dict[str, Any]], dict[str, Any]]


def post_json(url: str, body: dict[str, Any], timeout: float = 300) -> dict[str, Any]:
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_loopback(base_url: str) -> str:
    """Return base_url without a trailing slash, or raise if it is not a loopback host."""
    if not _is_loopback(urlparse(base_url).hostname or ""):
        raise ValueError(f"Ollama host must be loopback, got {base_url}")
    return base_url.rstrip("/")

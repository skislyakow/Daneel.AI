"""ASCII weather art from wttr.in with caching and a fallback domain."""

from __future__ import annotations

import time
from urllib.parse import quote

import httpx

BASE_URLS = ("https://wttr.in", "https://wttr.is")
CACHE_TTL = 600
FOOTER_MARKERS = ("follow @igor_chubin", "wttr.in", "wego", "pyphoon")

_cache: dict[tuple[str, str], tuple[float, str]] = {}


def clear_cache() -> None:
    """Drop cached weather art (mainly useful for tests)."""
    _cache.clear()


async def fetch_art(
    location: str,
    language: str = "en",
    *,
    client: httpx.AsyncClient | None = None,
) -> str | None:
    """Return today's ASCII weather art, or None if both domains fail."""
    place = location.strip()
    if not place:
        return None
    key = (place.lower(), language)
    cached = _cache.get(key)
    if cached and time.monotonic() - cached[0] < CACHE_TTL:
        return cached[1]

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    try:
        for base in BASE_URLS:
            url = f"{base}/{quote(place)}?T&m&1&lang={language}"
            try:
                response = await http.get(url)
                response.raise_for_status()
                response.encoding = "utf-8"
                text = _clean(response.text)
            except httpx.HTTPError:
                continue
            if text:
                _cache[key] = (time.monotonic(), text)
                return text
        return None
    finally:
        if owns_client:
            await http.aclose()


def _clean(text: str) -> str:
    """Remove the service footer and trailing blank lines."""
    lines = text.splitlines()
    while lines and lines[-1].strip() == "":
        lines.pop()
    while lines and any(marker in lines[-1].lower() for marker in FOOTER_MARKERS):
        lines.pop()
        while lines and lines[-1].strip() == "":
            lines.pop()
    return "\n".join(lines).strip()

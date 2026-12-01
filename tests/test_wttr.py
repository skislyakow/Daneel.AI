import httpx
import pytest

from daneel import wttr
from daneel.wttr import clear_cache, fetch_art


@pytest.fixture(autouse=True)
def empty_cache() -> None:
    clear_cache()
    yield
    clear_cache()


async def test_fetch_art_returns_clean_text_and_caches() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            text="Weather report:\n   \\  /  -6 C\n\nFollow @igor_chubin\n\n",
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    first = await fetch_art("Острогожск", "ru", client=http)
    second = await fetch_art("Острогожск", "ru", client=http)

    assert first == "Weather report:\n   \\  /  -6 C"
    assert second == first
    assert calls == 1
    await http.aclose()


async def test_fetch_art_falls_back_to_wttr_is(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wttr, "BASE_URLS", ("https://bad.test", "https://wttr.is"))

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "bad.test":
            return httpx.Response(500)
        return httpx.Response(200, text="fallback art")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    assert await fetch_art("Moscow", "en", client=http) == "fallback art"
    await http.aclose()


async def test_fetch_art_returns_none_when_all_domains_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wttr, "BASE_URLS", ("https://bad.test",))
    http = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(503))
    )

    assert await fetch_art("Moscow", "en", client=http) is None
    await http.aclose()

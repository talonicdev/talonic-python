"""AsyncTransport.request(): same semantics as SyncTransport."""

import httpx
import pytest
import respx

from talonic._config import TalonicConfig
from talonic._http import AsyncTransport
from talonic.errors import TalonicAuthError, TalonicRateLimitError, TalonicServerError


@pytest.fixture
async def transport():
    t = AsyncTransport(TalonicConfig(api_key="tlnc_test", max_retries=2))
    yield t
    await t.aclose()


@respx.mock
async def test_async_get_success(transport):
    respx.get("https://api.talonic.com/v1/ping").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    result = await transport.request("GET", "/v1/ping")
    assert result.data == {"ok": True}


@respx.mock
async def test_async_401(transport):
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(401, json={"code": "AUTH", "message": "bad"})
    )
    with pytest.raises(TalonicAuthError):
        await transport.request("GET", "/v1/x")


@respx.mock
async def test_async_429_retries(transport):
    route = respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            429,
            json={"code": "RL", "message": "rl"},
            headers={
                "X-RateLimit-Limit": "1",
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "1",
            },
        )
    )
    with pytest.raises(TalonicRateLimitError):
        await transport.request("GET", "/v1/x")
    assert route.call_count == 3


@respx.mock
async def test_async_long_retry_after_is_raised_instead_of_slept(transport, monkeypatch):
    async def no_sleep(_seconds):
        raise AssertionError("slept")

    monkeypatch.setattr("asyncio.sleep", no_sleep)
    route = respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            503,
            json={"code": "UNAVAILABLE", "message": "later", "retryable": True},
            headers={"Retry-After": "3600"},
        )
    )
    with pytest.raises(TalonicServerError) as caught:
        await transport.request("GET", "/v1/x")
    assert caught.value.retry_after_seconds == 3600.0
    assert route.call_count == 1

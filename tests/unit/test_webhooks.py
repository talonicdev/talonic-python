"""Webhook test and receipt contracts, checked offline through both public clients."""

import inspect
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from talonic import (
    AsyncTalonic,
    Talonic,
    TalonicError,
    TalonicNetworkError,
    TalonicRateLimitError,
    TalonicValidationError,
)

WEBHOOK = "3f2b8c1e-5a4d-4e6f-9a7b-0c1d2e3f4a5b"
DELIVERY = "dlv_0123456789abcdef"
PATH = f"/v1/webhooks/{WEBHOOK}"
KEY = "k" * 64
CURSOR = "b2Zmc2V0+/8=|x&y=%2F"
RECEIPT = {
    "delivery_id": DELIVERY,
    "webhook_id": WEBHOOK,
    "event": "webhook.test",
    "is_test": True,
    "status": "pending",
    "http_status": None,
    "failure_reason": None,
    "attempts": 0,
    "created_at": "2026-12-31T12:00:00.000Z",
    "delivered_at": None,
    "links": {"self": f"{PATH}/deliveries/{DELIVERY}"},
}
QUOTA = {
    "X-RateLimit-Limit": "100",
    "X-RateLimit-Remaining": "99",
    "X-RateLimit-Reset": "2027-01-01T00:00:00.000Z",
}


@pytest.fixture(params=[Talonic, AsyncTalonic], ids=["sync", "async"])
async def call(request, monkeypatch):
    monkeypatch.setattr("talonic._http.time.sleep", Mock())
    monkeypatch.setattr("talonic._http.asyncio.sleep", AsyncMock())

    async def run(handler, method, *args, retries=1, **kwargs):
        client = request.param(
            api_key="test-key", max_retries=retries, transport=httpx.MockTransport(handler)
        )
        try:
            result = getattr(client.webhooks, method)(*args, **kwargs)
            return await result if inspect.isawaitable(result) else result
        finally:
            if isinstance(client, AsyncTalonic):
                await client.aclose()
            else:
                client.close()

    return run


@pytest.mark.parametrize(
    "body",
    [
        None, "receiver-private", {}, {**RECEIPT, "delivery_id": "../unsafe"},
        {**RECEIPT, "webhook_id": "00000000-0000-4000-8000-000000000001"},
        {**RECEIPT, "is_test": False}, {**RECEIPT, "status": "delivered"},
        {**RECEIPT, "attempts": True}, {**RECEIPT, "links": {"self": "https://receiver.invalid"}},
    ],
)
async def test_unconfirmed_success_keeps_the_key_and_does_not_resend(call, body):
    handler = Mock(return_value=httpx.Response(202, json=body))
    with pytest.raises(TalonicError, match="same idempotency key") as error:
        await call(handler, "test", WEBHOOK, idempotency_key=KEY)
    assert error.value.code == "WEBHOOK_TEST_UNCONFIRMED"
    assert "receiver" not in str(error.value)
    assert KEY not in str(error.value)
    handler.assert_called_once()


async def test_test_sends_only_the_key_and_returns_the_receipt(call):
    handler = Mock(return_value=httpx.Response(202, headers=QUOTA, json=RECEIPT))
    result = await call(handler, "test", WEBHOOK, idempotency_key=KEY)

    handler.assert_called_once()
    req = handler.call_args.args[0]
    assert (req.method, req.url.raw_path) == ("POST", f"{PATH}/test".encode())
    assert req.headers.get_list("Idempotency-Key") == [KEY]
    assert req.content == b""
    assert "Content-Type" not in req.headers
    assert result.data == RECEIPT
    assert result.rate_limit.remaining == 99


async def test_deliveries_pass_the_cursor_back_unchanged(call):
    def handler(req):
        assert (req.method, req.url.path) == ("GET", f"{PATH}/deliveries")
        params = dict(req.url.params)
        last = params.get("cursor") == CURSOR
        assert params == ({"limit": "100", "cursor": CURSOR} if last else {})
        return httpx.Response(
            200,
            headers=QUOTA,
            json={
                "data": [RECEIPT],
                "pagination": {
                    "limit": 100 if last else 20,
                    "has_more": not last,
                    "next_cursor": None if last else CURSOR,
                },
            },
        )

    first = await call(handler, "deliveries", WEBHOOK)
    assert first.data["data"] == [RECEIPT]
    assert first.rate_limit.limit == 100
    following = first.data["pagination"]["next_cursor"]
    second = await call(handler, "deliveries", WEBHOOK, limit=100, cursor=following)
    assert second.data["pagination"] == {"limit": 100, "has_more": False, "next_cursor": None}


async def test_delivery_reads_one_receipt(call):
    unknown = {**RECEIPT, "status": "unknown", "attempts": 1, "failure_reason": "timeout"}
    handler = Mock(return_value=httpx.Response(200, headers=QUOTA, json=unknown))
    result = await call(handler, "delivery", WEBHOOK, DELIVERY)

    handler.assert_called_once()
    req = handler.call_args.args[0]
    assert (req.method, req.url.path) == ("GET", f"{PATH}/deliveries/{DELIVERY}")
    assert "Idempotency-Key" not in req.headers
    assert result.data == unknown
    assert result.rate_limit.remaining == 99


@pytest.mark.parametrize("failure", ["ReadTimeout", "RemoteProtocolError", "503", "409"])
async def test_every_automatic_retry_keeps_the_key(call, failure):
    keys = []

    def handler(req):
        keys.append(req.headers["Idempotency-Key"])
        if len(keys) > 1:
            return httpx.Response(202, json=RECEIPT)
        if failure.isdigit():
            return httpx.Response(int(failure), json={"code": "idempotency_request_in_progress"})
        raise getattr(httpx, failure)("reply lost", request=req)

    result = await call(handler, "test", WEBHOOK, idempotency_key=KEY)
    assert result.data == RECEIPT
    assert keys == [KEY, KEY]


async def test_lost_reply_raises_a_talonic_error_when_retries_are_off(call):
    handler = Mock(side_effect=httpx.RemoteProtocolError("reply lost"))
    with pytest.raises(TalonicNetworkError):
        await call(handler, "test", WEBHOOK, idempotency_key=KEY, retries=0)
    handler.assert_called_once()


async def test_long_test_quota_wait_is_left_to_the_caller(call):
    handler = Mock(return_value=httpx.Response(429, headers={"Retry-After": "600"}, json={}))
    with pytest.raises(TalonicRateLimitError) as caught:
        await call(handler, "test", WEBHOOK, idempotency_key=KEY)
    assert caught.value.retry_after_seconds == 600
    handler.assert_called_once()


BAD_WEBHOOK_IDS = ["", "wh_1", f"{WEBHOOK}/../x", f"{WEBHOOK}\n", f"{WEBHOOK}?x=1", None]
BAD_DELIVERY_IDS = ["", "dlv_1", "dlv_0123456789ABCDEF", f"{DELIVERY}\n", f"{DELIVERY}/..", None]
BAD_KEYS = ["", " ", "a b", "a\r\nb", "é", "x" * 65, None]


@pytest.mark.parametrize(
    ("method", "args", "options", "code"),
    [
        *[("test", (i,), {"idempotency_key": KEY}, "INVALID_WEBHOOK_ID") for i in BAD_WEBHOOK_IDS],
        *[("deliveries", (i,), {}, "INVALID_WEBHOOK_ID") for i in BAD_WEBHOOK_IDS],
        *[("delivery", (i, DELIVERY), {}, "INVALID_WEBHOOK_ID") for i in BAD_WEBHOOK_IDS],
        *[("delivery", (WEBHOOK, i), {}, "INVALID_DELIVERY_ID") for i in BAD_DELIVERY_IDS],
        *[
            ("test", (WEBHOOK,), {"idempotency_key": key}, "INVALID_IDEMPOTENCY_KEY")
            for key in BAD_KEYS
        ],
        *[
            ("deliveries", (WEBHOOK,), {"limit": n}, "INVALID_LIMIT")
            for n in (0, 101, True, 1.5, "20")
        ],
        *[("deliveries", (WEBHOOK,), {"cursor": c}, "INVALID_CURSOR") for c in ("", 1)],
    ],
)
async def test_invalid_input_stops_before_sending(call, method, args, options, code):
    handler = Mock()
    with pytest.raises(TalonicValidationError) as caught:
        await call(handler, method, *args, **options)
    assert caught.value.code == code
    handler.assert_not_called()

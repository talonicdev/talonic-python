"""Webhooks resource — test, deliveries, delivery. 3 ops.

These routes need a Talonic server that provides webhook receipts. The SDK
checks IDs, limits and keys before sending, so a value can never change the path.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit
from talonic._types.webhook import WebhookReceipt, WebhookReceiptPage
from talonic.errors import TalonicError, TalonicValidationError
from talonic.resources._base import compact, is_operation_key

_WEBHOOK_ID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_DELIVERY_ID = re.compile(r"dlv_[0-9a-f]{16}")


def _webhook_path(webhook_id: str) -> str:
    if not isinstance(webhook_id, str) or not _WEBHOOK_ID.fullmatch(webhook_id):
        raise TalonicValidationError(
            message="webhook_id must be a UUID.", code="INVALID_WEBHOOK_ID"
        )
    return f"/v1/webhooks/{webhook_id}"


def _delivery_path(webhook_id: str, delivery_id: str) -> str:
    path = _webhook_path(webhook_id)
    if not isinstance(delivery_id, str) or not _DELIVERY_ID.fullmatch(delivery_id):
        raise TalonicValidationError(
            message="delivery_id must be dlv_ followed by 16 lowercase hex characters.",
            code="INVALID_DELIVERY_ID",
        )
    return f"{path}/deliveries/{delivery_id}"


def _page_params(limit: int | None, cursor: str | None) -> dict[str, Any]:
    # bool is an int in Python, so True would otherwise pass as a limit of 1.
    if limit is not None and (
        isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100
    ):
        raise TalonicValidationError(
            message="limit must be an integer from 1 to 100.", code="INVALID_LIMIT"
        )
    # An empty cursor could silently restart at the first page.
    if cursor is not None and (not isinstance(cursor, str) or not cursor):
        raise TalonicValidationError(
            message="cursor must be a non-empty string.", code="INVALID_CURSOR"
        )
    return compact(limit=limit, cursor=cursor)


def _check_test_key(key: str) -> None:
    if not is_operation_key(key):
        raise TalonicValidationError(
            message="idempotency_key must contain 1 to 64 visible ASCII characters without spaces.",
            code="INVALID_IDEMPOTENCY_KEY",
        )


def _timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _test_receipt(
    response: WithRateLimit[WebhookReceipt], webhook_id: str
) -> WithRateLimit[WebhookReceipt]:
    # A successful HTTP status alone does not prove which test was accepted.
    data = response.data if isinstance(response.data, dict) else {}
    hook = data.get("webhook_id")
    delivery = data.get("delivery_id")
    attempts = data.get("attempts")
    http = data.get("http_status")
    delivered = data.get("delivered_at")
    status = data.get("status")
    links = data.get("links")
    if (
        isinstance(hook, str)
        and hook.lower() == webhook_id.lower()
        and isinstance(delivery, str)
        and _DELIVERY_ID.fullmatch(delivery)
        and data.get("event") == "webhook.test"
        and data.get("is_test") is True
        and status in ("pending", "unknown", "failed", "delivered")
        and type(attempts) is int
        and 0 <= attempts <= 9007199254740991
        and "http_status" in data
        and (http is None or (type(http) is int and 100 <= http <= 599))
        and "failure_reason" in data
        and (data.get("failure_reason") is None or isinstance(data["failure_reason"], str))
        and _timestamp(data.get("created_at"))
        and "delivered_at" in data
        and ((delivered is None and status != "delivered") or _timestamp(delivered))
        and isinstance(links, dict)
        and links.get("self") == f"/v1/webhooks/{hook}/deliveries/{delivery}"
    ):
        return response
    raise TalonicError(
        code="WEBHOOK_TEST_UNCONFIRMED",
        message="The test may have been sent, but its receipt could not be confirmed. "
        "Reuse the same idempotency key.",
    )


class Webhooks:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def test(self, webhook_id: str, *, idempotency_key: str) -> WithRateLimit[WebhookReceipt]:
        """Send a `webhook.test` event to the webhook's registered URL.

        Save a unique `idempotency_key` before the first call and reuse it for
        every retry of the same test. Automatic retries send the same key. A new
        key starts another test, and an `unknown` receipt may already have
        arrived. Read the receipt with `delivery()` before deciding.

        The webhook must be active. A workspace can start 5 tests per 10 minutes.
        """
        path = _webhook_path(webhook_id)
        _check_test_key(idempotency_key)
        response = self._t.request("POST", f"{path}/test", idempotency_key=idempotency_key)
        return _test_receipt(response, webhook_id)

    def deliveries(
        self, webhook_id: str, *, limit: int | None = None, cursor: str | None = None
    ) -> WithRateLimit[WebhookReceiptPage]:
        """List receipts for one webhook. `limit` is 1 to 100, 20 by default.

        Pass `pagination.next_cursor` unchanged as `cursor` to read the next
        page. A null cursor marks the last page.
        """
        path = _webhook_path(webhook_id)
        return self._t.request("GET", f"{path}/deliveries", params=_page_params(limit, cursor))

    def delivery(self, webhook_id: str, delivery_id: str) -> WithRateLimit[WebhookReceipt]:
        """Read one receipt."""
        return self._t.request("GET", _delivery_path(webhook_id, delivery_id))


class AsyncWebhooks:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def test(self, webhook_id: str, *, idempotency_key: str) -> WithRateLimit[WebhookReceipt]:
        """Send a `webhook.test` event. See `Webhooks.test` for keys and retries."""
        path = _webhook_path(webhook_id)
        _check_test_key(idempotency_key)
        response = await self._t.request("POST", f"{path}/test", idempotency_key=idempotency_key)
        return _test_receipt(response, webhook_id)

    async def deliveries(
        self, webhook_id: str, *, limit: int | None = None, cursor: str | None = None
    ) -> WithRateLimit[WebhookReceiptPage]:
        """List receipts for one webhook. See `Webhooks.deliveries` for paging."""
        path = _webhook_path(webhook_id)
        return await self._t.request(
            "GET", f"{path}/deliveries", params=_page_params(limit, cursor)
        )

    async def delivery(self, webhook_id: str, delivery_id: str) -> WithRateLimit[WebhookReceipt]:
        """Read one receipt."""
        return await self._t.request("GET", _delivery_path(webhook_id, delivery_id))

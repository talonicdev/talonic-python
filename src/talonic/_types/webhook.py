"""Webhook receipt shapes. Responses stay plain dicts at runtime."""

from __future__ import annotations

from typing import Literal, TypedDict


class WebhookReceiptLinks(TypedDict):
    self: str


class WebhookReceipt(TypedDict):
    """One recorded delivery. It carries no destination URL and no payload.

    `unknown` means the outcome could not be established. The event may have arrived.
    """

    delivery_id: str
    webhook_id: str
    event: str
    is_test: bool
    status: Literal["pending", "unknown", "failed", "delivered"]
    http_status: int | None
    failure_reason: str | None
    attempts: int
    created_at: str
    delivered_at: str | None
    links: WebhookReceiptLinks


class WebhookReceiptPagination(TypedDict):
    limit: int
    has_more: bool
    next_cursor: str | None


class WebhookReceiptPage(TypedDict):
    data: list[WebhookReceipt]
    pagination: WebhookReceiptPagination

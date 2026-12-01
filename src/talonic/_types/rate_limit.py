"""RateLimitInfo: parsed from X-RateLimit-* headers; WithRateLimit[T]: generic wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Generic, TypeVar

import httpx

from talonic._types.cost import CostInfo

T = TypeVar("T")


@dataclass(frozen=True)
class RateLimitInfo:
    """Parsed X-RateLimit-* response headers.

    Attributes:
        limit:      Requests allowed per day for this kind of call.
        remaining:  Requests left today.
        reset_at:   Unix epoch seconds when the count resets (midnight UTC).
    """

    limit: int
    remaining: int
    reset_at: int


@dataclass
class WithRateLimit(Generic[T]):
    """Generic wrapper returned by every successful SDK call.

    Attributes:
        data:        The endpoint's payload (e.g. DocumentList, Extraction, ...).
        rate_limit:  Parsed X-RateLimit-* info, or None when the response
                     carried no rate-limit headers.
        cost:        Parsed X-Talonic-Cost-* info, or None on read endpoints.
    """

    data: T
    rate_limit: RateLimitInfo | None
    cost: CostInfo | None


def _reset_epoch_seconds(value: str) -> int:
    """Epoch seconds from the `X-RateLimit-Reset` header.

    The API sends an ISO 8601 timestamp (`2026-12-02T00:00:00.000Z`); plain
    epoch seconds are accepted too. Raises ValueError for anything else.
    """
    text = value.strip()
    try:
        return int(text)
    except ValueError:
        pass
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"  # datetime.fromisoformat reads "Z" only from Python 3.11
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp())


def parse_rate_limit(headers: httpx.Headers) -> RateLimitInfo | None:
    """Return a RateLimitInfo when all three X-RateLimit-* headers are present, else None.

    The API sends these headers only for workspaces with a daily request limit;
    workspaces without one get none, and this returns None.

    Conservative on purpose: a sentinel "all-zero" or "partial" value silently
    conflated "no limit configured" with "limit hit" in the Node SDK before
    0.1.8; returning None keeps that ambiguity out of the type.
    """
    try:
        limit = int(headers["X-RateLimit-Limit"])
        remaining = int(headers["X-RateLimit-Remaining"])
        reset_at = _reset_epoch_seconds(headers["X-RateLimit-Reset"])
    except (KeyError, ValueError):
        return None
    return RateLimitInfo(limit=limit, remaining=remaining, reset_at=reset_at)

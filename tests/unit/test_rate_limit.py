"""RateLimitInfo + WithRateLimit[T] generic wrapper."""

from datetime import datetime, timezone

import httpx
import pytest

from talonic._types.rate_limit import RateLimitInfo, WithRateLimit, parse_rate_limit

MIDNIGHT = int(datetime(2026, 12, 2, tzinfo=timezone.utc).timestamp())


def headers(**kwargs) -> httpx.Headers:
    return httpx.Headers(kwargs)


def test_parse_rate_limit_present():
    h = headers(
        **{
            "X-RateLimit-Limit": "100",
            "X-RateLimit-Remaining": "42",
            "X-RateLimit-Reset": "1700000000",
        }
    )
    rl = parse_rate_limit(h)
    assert rl == RateLimitInfo(limit=100, remaining=42, reset_at=1700000000)


@pytest.mark.parametrize(
    "reset",
    [
        "2026-12-02T00:00:00.000Z",  # exactly what the API sends: midnight UTC, ISO 8601
        "2026-12-02T00:00:00Z",
        "2026-12-02T00:00:00+00:00",
        "2026-12-02T01:00:00+01:00",
    ],
)
def test_parse_rate_limit_reads_the_iso_reset_the_api_sends(reset):
    h = headers(
        **{
            "X-RateLimit-Limit": "25000",
            "X-RateLimit-Remaining": "24990",
            "X-RateLimit-Reset": reset,
        }
    )
    assert parse_rate_limit(h) == RateLimitInfo(limit=25000, remaining=24990, reset_at=MIDNIGHT)


def test_parse_rate_limit_absent_returns_none():
    assert parse_rate_limit(headers()) is None


def test_parse_rate_limit_partial_returns_none():
    """If only some headers are present, treat the value as missing (defensive)."""
    h = headers(**{"X-RateLimit-Limit": "100"})
    assert parse_rate_limit(h) is None


def test_with_rate_limit_wraps_payload():
    rl = RateLimitInfo(limit=10, remaining=9, reset_at=1)
    wrapped = WithRateLimit(data={"k": "v"}, rate_limit=rl, cost=None)
    assert wrapped.data == {"k": "v"}
    assert wrapped.rate_limit is rl
    assert wrapped.cost is None


@pytest.mark.parametrize("bad", [{}, "", "abc"])
def test_parse_rate_limit_garbage_returns_none(bad):
    """Non-integer header values shouldn't crash; treat as missing."""
    if isinstance(bad, dict):
        assert parse_rate_limit(headers()) is None
    else:
        h = headers(
            **{"X-RateLimit-Limit": bad, "X-RateLimit-Remaining": bad, "X-RateLimit-Reset": bad}
        )
        assert parse_rate_limit(h) is None

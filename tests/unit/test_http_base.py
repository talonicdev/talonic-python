"""BaseTransport pure helpers: headers, retry decision, backoff."""

import httpx
import pytest

from talonic._config import TalonicConfig
from talonic._http import BaseTransport


@pytest.fixture
def base():
    return BaseTransport(TalonicConfig(api_key="tlnc_test"))


def test_build_headers_includes_auth_and_user_agent(base):
    h = base._build_headers()
    assert h["Authorization"] == "Bearer tlnc_test"
    assert h["User-Agent"].startswith("talonic-python/")
    assert h["Accept"] == "application/json"


@pytest.mark.parametrize(
    "status, retryable, expected",
    [
        (200, None, False),
        (400, None, False),
        (401, None, False),
        (404, None, False),
        (429, None, True),
        (500, None, True),
        (502, None, True),
        (503, None, True),
        (504, None, True),
        (500, False, False),  # API explicitly marked non-retryable
    ],
)
def test_should_retry_status_code(base, status, retryable, expected):
    body = None if retryable is None else {"retryable": retryable}
    assert base._should_retry_status(status, body) is expected


def test_should_retry_caps_attempts(base):
    assert base._should_retry_attempt(0) is True
    assert base._should_retry_attempt(2) is True
    assert base._should_retry_attempt(3) is False  # max_retries=3 → 4 total attempts


def test_backoff_delay_grows_exponentially(base):
    d0 = base._backoff_delay(0)
    d1 = base._backoff_delay(1)
    d2 = base._backoff_delay(2)
    # Test the caps rather than relying on random ordering (full jitter means
    # any sample could be smaller than a sample from a lower-cap range).
    assert d0 <= 0.5
    assert d1 <= 1.0
    assert d2 <= 2.0


def test_backoff_delay_respects_retry_after_header(base):
    h = httpx.Headers({"Retry-After": "2"})
    assert base._retry_after_seconds(h) == 2.0


def test_retry_after_missing_returns_none(base):
    assert base._retry_after_seconds(httpx.Headers()) is None


@pytest.mark.parametrize("raw", ["-1", "nan", "inf", "soon"])
def test_retry_after_ignores_unusable_values(base, raw):
    assert base._retry_after_seconds(httpx.Headers({"Retry-After": raw})) is None


SENT = "Thu, 31 Dec 2026 12:00:00 GMT"


@pytest.mark.parametrize(
    ("until", "delay"),
    [
        ("Thu, 31 Dec 2026 12:00:30 GMT", 30.0),
        ("Thu, 31 Dec 2026 12:01:00 GMT", 60.0),
        ("Thu, 31 Dec 2026 12:01:01 GMT", None),
        ("Fri, 01 Jan 2027 00:00:00 GMT", None),
    ],
)
def test_retry_after_date_is_measured_from_the_response_date(base, monkeypatch, until, delay):
    monkeypatch.setattr("talonic._http.time.time", lambda: pytest.fail("used the local clock"))
    assert base._retry_delay(httpx.Headers({"Retry-After": until, "Date": SENT}), 0) == delay


@pytest.mark.parametrize("sent", [{}, {"Date": "soon"}])
def test_retry_after_date_uses_the_local_clock_without_a_response_date(base, monkeypatch, sent):
    monkeypatch.setattr("talonic._http.time.time", lambda: 1798718400.0)  # SENT
    headers = httpx.Headers({"Retry-After": "Thu, 31 Dec 2026 12:00:30 GMT", **sent})
    assert base._retry_after_seconds(headers) == 30.0


@pytest.mark.parametrize("until", [SENT, "Thu, 31 Dec 2026 11:00:00 GMT"])
def test_retry_after_date_that_has_passed_uses_backoff(base, monkeypatch, until):
    monkeypatch.setattr(base, "_backoff_delay", lambda _: 0.25)
    assert base._retry_delay(httpx.Headers({"Retry-After": until, "Date": SENT}), 0) == 0.25


def test_zero_retry_after_skips_backoff(base, monkeypatch):
    monkeypatch.setattr(base, "_backoff_delay", lambda _: pytest.fail("unexpected backoff"))
    assert base._retry_delay(httpx.Headers({"Retry-After": "0"}), 0) == 0.0


def test_retry_delay_waits_up_to_a_minute_and_no_longer(base):
    assert base._retry_delay(httpx.Headers({"Retry-After": "0.5"}), 0) == 0.5
    assert base._retry_delay(httpx.Headers({"Retry-After": "60"}), 0) == 60.0
    assert base._retry_delay(httpx.Headers({"Retry-After": "61"}), 0) is None
    assert base._retry_delay(httpx.Headers(), 0) <= 0.5

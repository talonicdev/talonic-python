"""SyncTransport.request(): success, retry, error mapping, header parsing."""

import httpx
import pytest
import respx

from talonic._config import TalonicConfig
from talonic._http import SyncTransport
from talonic._types.cost import CostInfo
from talonic._types.rate_limit import RateLimitInfo
from talonic.errors import (
    TalonicAuthError,
    TalonicNotFoundError,
    TalonicRateLimitError,
    TalonicServerError,
    TalonicValidationError,
)


@pytest.fixture
def transport():
    return SyncTransport(TalonicConfig(api_key="tlnc_test", max_retries=2))


@respx.mock
def test_get_success_parses_rate_limit_and_cost(transport):
    respx.get("https://api.talonic.com/v1/ping").mock(
        return_value=httpx.Response(
            200,
            json={"ok": True},
            headers={
                "X-RateLimit-Limit": "100",
                "X-RateLimit-Remaining": "99",
                "X-RateLimit-Reset": "1700000000",
                "X-Talonic-Cost-Credits": "5",
            },
        )
    )
    result = transport.request("GET", "/v1/ping")
    assert result.data == {"ok": True}
    assert result.rate_limit == RateLimitInfo(100, 99, 1700000000)
    assert isinstance(result.cost, CostInfo)
    assert result.cost.cost_credits == 5


@respx.mock
def test_401_raises_auth_error(transport):
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            401, json={"code": "AUTH", "message": "bad", "request_id": "rq_1"}
        )
    )
    with pytest.raises(TalonicAuthError) as exc:
        transport.request("GET", "/v1/x")
    assert exc.value.status == 401
    assert exc.value.code == "AUTH"
    assert exc.value.request_id == "rq_1"


@respx.mock
def test_404_raises_not_found(transport):
    respx.get("https://api.talonic.com/v1/x").mock(return_value=httpx.Response(404, json={}))
    with pytest.raises(TalonicNotFoundError):
        transport.request("GET", "/v1/x")


@respx.mock
def test_429_retries_then_raises(transport):
    route = respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            429,
            json={"code": "RL", "message": "rate limited"},
            headers={
                "X-RateLimit-Limit": "1",
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "1700000000",
            },
        )
    )
    with pytest.raises(TalonicRateLimitError) as exc:
        transport.request("GET", "/v1/x")
    assert route.call_count == 3  # 1 initial + 2 retries (max_retries=2)
    assert exc.value.rate_limit is not None
    assert exc.value.rate_limit.limit == 1


@respx.mock
def test_500_retries_then_succeeds(transport):
    route = respx.get("https://api.talonic.com/v1/x").mock(
        side_effect=[
            httpx.Response(500, json={"message": "boom"}),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    result = transport.request("GET", "/v1/x")
    assert result.data == {"ok": True}
    assert route.call_count == 2


@respx.mock
def test_500_retryable_false_skips_retry(transport):
    route = respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(500, json={"message": "fatal", "retryable": False})
    )
    with pytest.raises(TalonicServerError):
        transport.request("GET", "/v1/x")
    assert route.call_count == 1


@respx.mock
def test_text_response_is_returned_as_text(transport):
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(200, text="a,b\n1,2\n", headers={"content-type": "text/csv"})
    )
    assert transport.request("GET", "/v1/x").data == "a,b\n1,2\n"


@respx.mock
def test_empty_success_body_is_empty_dict(transport):
    respx.delete("https://api.talonic.com/v1/x").mock(return_value=httpx.Response(204))
    assert transport.request("DELETE", "/v1/x").data == {}


@respx.mock
def test_production_error_shape(transport):
    """Shape captured from api.talonic.com on 2026-11-13."""
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            401,
            json={
                "statusCode": 401,
                "code": "AUTH_REQUIRED",
                "error": "unauthorized",
                "message": "Invalid or revoked API key.",
                "retryable": False,
                "request_id": "req_4caee46a36824ec2",
                "timestamp": "2026-11-13T11:42:52.978Z",
                "path": "/v1/x",
            },
        )
    )
    with pytest.raises(TalonicAuthError) as exc:
        transport.request("GET", "/v1/x")
    assert exc.value.code == "AUTH_REQUIRED"
    assert exc.value.message == "Invalid or revoked API key."
    assert exc.value.request_id == "req_4caee46a36824ec2"


@respx.mock
def test_endpoint_level_error_shape_uses_error_string_as_code(transport):
    """POST /v1/extract answers `{error: "<code>", message}` for input problems."""
    respx.post("https://api.talonic.com/v1/extract").mock(
        return_value=httpx.Response(
            400,
            json={"error": "missing_document", "message": "Provide one of: file, file_url."},
            headers={"x-request-id": "req_from_header"},
        )
    )
    with pytest.raises(TalonicValidationError) as exc:
        transport.request("POST", "/v1/extract")
    assert exc.value.code == "missing_document"
    assert exc.value.request_id == "req_from_header"


@respx.mock
def test_nested_error_shape(transport):
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            404,
            json={"error": {"code": "NOT_FOUND", "message": "gone", "request_id": "rq_9"}},
        )
    )
    with pytest.raises(TalonicNotFoundError) as exc:
        transport.request("GET", "/v1/x")
    assert (exc.value.code, exc.value.message, exc.value.request_id) == (
        "NOT_FOUND",
        "gone",
        "rq_9",
    )


@respx.mock
def test_validation_message_list_is_joined(transport):
    respx.post("https://api.talonic.com/v1/jobs").mock(
        return_value=httpx.Response(
            400,
            json={"code": "VALIDATION_ERROR", "message": ["schema_id must be a UUID", "bad name"]},
        )
    )
    with pytest.raises(TalonicValidationError) as exc:
        transport.request("POST", "/v1/jobs", json={})
    assert exc.value.message == "schema_id must be a UUID; bad name"
    assert str(exc.value) == "schema_id must be a UUID; bad name"


@respx.mock
@pytest.mark.parametrize("body", ["<html>bad gateway</html>", "[1, 2]", ""])
def test_non_object_error_body_still_maps_by_status(body):
    transport = SyncTransport(TalonicConfig(api_key="tlnc_test", max_retries=0))
    respx.get("https://api.talonic.com/v1/x").mock(return_value=httpx.Response(502, text=body))
    with pytest.raises(TalonicServerError) as exc:
        transport.request("GET", "/v1/x")
    assert exc.value.status == 502
    assert exc.value.message


@respx.mock
def test_429_with_the_iso_reset_the_api_sends_carries_rate_limit(transport):
    respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            429,
            json={"error": "rate_limit_exceeded", "message": "Daily limit reached"},
            headers={
                "X-RateLimit-Limit": "1000",
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "2026-12-02T00:00:00.000Z",
            },
        )
    )
    with pytest.raises(TalonicRateLimitError) as exc:
        transport.request("GET", "/v1/x")
    assert exc.value.rate_limit == RateLimitInfo(limit=1000, remaining=0, reset_at=1796169600)
    assert exc.value.code == "rate_limit_exceeded"


@respx.mock
def test_long_retry_after_is_raised_instead_of_slept(transport, monkeypatch):
    def no_sleep(_seconds):
        raise AssertionError("slept")

    monkeypatch.setattr("time.sleep", no_sleep)
    route = respx.get("https://api.talonic.com/v1/x").mock(
        return_value=httpx.Response(
            429,
            json={"code": "RATE_LIMITED", "message": "later", "retryable": True},
            headers={"Retry-After": "3600"},
        )
    )
    with pytest.raises(TalonicRateLimitError) as caught:
        transport.request("GET", "/v1/x")
    assert caught.value.retry_after_seconds == 3600.0
    assert route.call_count == 1

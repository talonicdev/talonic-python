"""Extractions resource — list, get, get_data (dict & csv), patch. 4 ops."""

import json

import httpx
import pytest
import respx

from talonic.errors import TalonicError, TalonicNotFoundError, TalonicValidationError
from talonic.resources.extractions import AsyncExtractions, Extractions


@respx.mock
def test_list(sync_transport):
    respx.get("https://api.talonic.com/v1/extractions").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    route = respx.routes[0]
    Extractions(sync_transport).list(document_id="d1", status="complete", order="asc", limit=5)
    assert dict(route.calls.last.request.url.params) == {
        "document_id": "d1",
        "status": "complete",
        "limit": "5",
        "order": "asc",
    }


@respx.mock
def test_get(sync_transport):
    route = respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(200, json={"id": "e1"})
    )
    assert Extractions(sync_transport).get("e1").data == {"id": "e1"}
    assert not route.calls.last.request.url.query


@respx.mock
def test_read_saved_run_preserves_evidence_and_rate_limit(sync_transport):
    request_id = "req_a+b&c=d"
    payload = {
        "id": "e1",
        "request_id": request_id,
        "status": "complete",
        "data": {"amount": [85, 15]},
        "provenance": {"amount": [None, {"page": 2, "source_text": "GBP 15.00"}]},
    }
    route = respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(
            200,
            json=payload,
            headers={
                "X-RateLimit-Limit": "100",
                "X-RateLimit-Remaining": "90",
                "X-RateLimit-Reset": "1798000000",
            },
        )
    )
    result = Extractions(sync_transport).get("e1", request_id=request_id, include_provenance=True)
    assert dict(route.calls.last.request.url.params) == {
        "request_id": request_id,
        "include_provenance": "true",
    }
    assert result.data == payload
    assert result.rate_limit.remaining == 90


@respx.mock
async def test_read_extraction_async(async_transport):
    client = AsyncExtractions(async_transport)
    route = respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(200, json={"id": "e1", "request_id": "req_B"})
    )
    await client.get("e1")
    assert not route.calls.last.request.url.query
    await client.get("e1", include_provenance=True)
    assert dict(route.calls.last.request.url.params) == {"include_provenance": "true"}
    saved = await client.get("e1", request_id="req_B")
    assert dict(route.calls.last.request.url.params) == {"request_id": "req_B"}
    assert saved.data["request_id"] == "req_B"


@pytest.mark.parametrize("value", ["", "  ", 0, False])
@respx.mock
async def test_reject_invalid_run_before_reading(sync_transport, async_transport, value):
    with pytest.raises(TalonicValidationError, match="request_id"):
        Extractions(sync_transport).get("e1", request_id=value)
    with pytest.raises(TalonicValidationError, match="request_id"):
        await AsyncExtractions(async_transport).get("e1", request_id=value)
    assert not respx.calls


@respx.mock
def test_reject_string_flag(sync_transport):
    with pytest.raises(TalonicValidationError, match="include_provenance"):
        Extractions(sync_transport).get("e1", include_provenance="false")
    assert not respx.calls


@respx.mock
def test_missing_saved_run_never_retries_with_current_capture(sync_transport):
    route = respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(404, json={"message": "No stored result"})
    )
    with pytest.raises(TalonicNotFoundError):
        Extractions(sync_transport).get("e1", request_id="req_missing")
    assert route.call_count == 1
    assert dict(route.calls.last.request.url.params) == {"request_id": "req_missing"}


@pytest.mark.parametrize(
    "body",
    [
        {"id": "e1", "status": "complete"},
        {"id": "e1", "request_id": "req_A"},
        {"id": "e2", "request_id": "req_B"},
        [],
    ],
)
@respx.mock
async def test_server_must_identify_the_requested_result(async_transport, body):
    route = respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(200, json=body)
    )
    with pytest.raises(TalonicError) as error:
        await AsyncExtractions(async_transport).get("e1", request_id="req_B")
    assert error.value.code == "EXTRACTION_RESULT_MISMATCH"
    assert route.call_count == 1


@respx.mock
def test_get_data_json(sync_transport):
    respx.get("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, json={"vendor_name": "Acme"})
    )
    r = Extractions(sync_transport).get_data("e1")
    assert r.data == {"vendor_name": "Acme"}


@respx.mock
def test_get_data_csv(sync_transport):
    respx.get("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(
            200, text="vendor_name\nAcme\n", headers={"content-type": "text/csv"}
        )
    )
    route = respx.routes[0]
    csv = Extractions(sync_transport).get_data("e1", format="csv")
    assert csv == "vendor_name\nAcme\n"
    assert dict(route.calls.last.request.url.params) == {"format": "csv"}


@respx.mock
def test_get_data_csv_error_is_a_talonic_error(sync_transport):
    respx.get("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(404, json={"code": "RESOURCE_NOT_FOUND", "message": "nope"})
    )
    with pytest.raises(TalonicNotFoundError):
        Extractions(sync_transport).get_data("e1", format="csv")


@respx.mock
def test_patch_sends_flat_field_map(sync_transport):
    """The API reads the body as {field name: corrected value} — no wrapper key."""
    route = respx.patch("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, json={"cells_written": ["vendor_name"]})
    )
    Extractions(sync_transport).patch(
        "e1", corrections={"vendor_name": "Acme Corp", "total_amount": 1275.5}
    )
    assert json.loads(route.calls.last.request.read()) == {
        "vendor_name": "Acme Corp",
        "total_amount": 1275.5,
    }


@respx.mock
def test_patch_flattens_node_style_list(sync_transport):
    route = respx.patch("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, json={})
    )
    Extractions(sync_transport).patch(
        "e1",
        corrections=[
            {"field": "vendor_name", "value": "Acme Corp"},
            {"field": "paid", "value": None},
        ],
    )
    assert json.loads(route.calls.last.request.read()) == {
        "vendor_name": "Acme Corp",
        "paid": None,
    }


@pytest.mark.parametrize("bad", [{}, [], [{"path": "vendor_name", "value": "x"}]])
def test_patch_rejects_empty_or_malformed(sync_transport, bad):
    with pytest.raises(TalonicValidationError):
        Extractions(sync_transport).patch("e1", corrections=bad)


@respx.mock
async def test_patch_async(async_transport):
    route = respx.patch("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, json={})
    )
    await AsyncExtractions(async_transport).patch("e1", corrections={"a": 1})
    assert json.loads(route.calls.last.request.read()) == {"a": 1}


@respx.mock
async def test_get_data_csv_async(async_transport):
    respx.get("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, text="a,b\n1,2\n", headers={"content-type": "text/csv"})
    )
    assert await AsyncExtractions(async_transport).get_data("e1", format="csv") == "a,b\n1,2\n"


@respx.mock
async def test_get_data_async(async_transport):
    respx.get("https://api.talonic.com/v1/extractions/e1/data").mock(
        return_value=httpx.Response(200, json={})
    )
    await AsyncExtractions(async_transport).get_data("e1")

"""Extractions resource — list, get, get_data (dict & csv), patch. 4 ops."""

import json

import httpx
import pytest
import respx

from talonic.errors import TalonicNotFoundError, TalonicValidationError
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
    respx.get("https://api.talonic.com/v1/extractions/e1").mock(
        return_value=httpx.Response(200, json={"id": "e1"})
    )
    Extractions(sync_transport).get("e1")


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

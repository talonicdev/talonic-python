"""Documents resource — list, get, get_markdown, re_extract, delete, filter. 6 ops."""

import json

import httpx
import pytest
import respx

from talonic.errors import TalonicValidationError
from talonic.resources.documents import AsyncDocuments, Documents


@respx.mock
def test_list_with_params(sync_transport):
    route = respx.get("https://api.talonic.com/v1/documents").mock(
        return_value=httpx.Response(200, json={"data": [], "pagination": {}})
    )
    Documents(sync_transport).list(limit=50, status="completed", search="invoice")
    q = dict(route.calls.last.request.url.params)
    assert q == {"limit": "50", "status": "completed", "search": "invoice"}


@respx.mock
def test_get(sync_transport):
    respx.get("https://api.talonic.com/v1/documents/d1").mock(
        return_value=httpx.Response(200, json={"id": "d1"})
    )
    assert Documents(sync_transport).get("d1").data["id"] == "d1"


@respx.mock
def test_get_markdown(sync_transport):
    respx.get("https://api.talonic.com/v1/documents/d1/markdown").mock(
        return_value=httpx.Response(200, json={"markdown": "# Invoice\n..."})
    )
    assert Documents(sync_transport).get_markdown("d1").data["markdown"].startswith("# Invoice")


@respx.mock
def test_re_extract_sends_no_body(sync_transport):
    route = respx.post("https://api.talonic.com/v1/documents/d1/re-extract").mock(
        return_value=httpx.Response(200, json={"id": "d1", "status": "processing"})
    )
    assert Documents(sync_transport).re_extract("d1").data["status"] == "processing"
    assert route.calls.last.request.read() == b""


@respx.mock
def test_delete(sync_transport):
    respx.delete("https://api.talonic.com/v1/documents/d1").mock(
        return_value=httpx.Response(200, json={"deleted": True})
    )
    assert Documents(sync_transport).delete("d1").data == {"deleted": True}


@respx.mock
def test_filter_shapes_body_for_the_api(sync_transport):
    """Wire contract: conditions/sort use `fieldId`, paging is `page`, the source is `source_id`."""
    route = respx.post("https://api.talonic.com/v1/documents/filter").mock(
        return_value=httpx.Response(200, json={"data": [], "total": 0})
    )
    Documents(sync_transport).filter(
        conditions=[
            {"field": "vendor.name", "operator": "is_not_empty"},
            {"fieldId": "f-1", "operator": "between", "value": 10, "valueTo": 20},
            {"field_id": "f-2", "operator": "between", "value": 0, "value_to": 5},
        ],
        sort={"field": "created_at", "direction": "desc"},
        search="acme",
        page=2,
        limit=20,
        source_connection_id="src-1",
    )
    assert json.loads(route.calls.last.request.read()) == {
        "conditions": [
            {"fieldId": "vendor.name", "operator": "is_not_empty"},
            {"fieldId": "f-1", "operator": "between", "value": 10, "valueTo": 20},
            {"fieldId": "f-2", "operator": "between", "value": 0, "valueTo": 5},
        ],
        "search": "acme",
        "sort": {"fieldId": "created_at", "direction": "desc"},
        "page": 2,
        "limit": 20,
        "source_id": "src-1",
    }


@respx.mock
def test_filter_minimal_body(sync_transport):
    route = respx.post("https://api.talonic.com/v1/documents/filter").mock(
        return_value=httpx.Response(200, json={"data": [], "total": 0})
    )
    Documents(sync_transport).filter(conditions=[{"field": "total", "operator": "gt", "value": 0}])
    assert json.loads(route.calls.last.request.read()) == {
        "conditions": [{"fieldId": "total", "operator": "gt", "value": 0}]
    }


def test_filter_condition_without_field_raises(sync_transport):
    with pytest.raises(TalonicValidationError, match="field"):
        Documents(sync_transport).filter(conditions=[{"operator": "eq", "value": 1}])


def test_filter_condition_without_operator_raises(sync_transport):
    with pytest.raises(TalonicValidationError, match="operator"):
        Documents(sync_transport).filter(conditions=[{"field": "total", "value": 1}])


@respx.mock
def test_list_order_and_cursor(sync_transport):
    route = respx.get("https://api.talonic.com/v1/documents").mock(
        return_value=httpx.Response(200, json={"data": [], "pagination": {}})
    )
    Documents(sync_transport).list(cursor="abc", order="asc", source_id="s1", after="2026-01-01")
    assert dict(route.calls.last.request.url.params) == {
        "cursor": "abc",
        "order": "asc",
        "source_id": "s1",
        "after": "2026-01-01",
    }


@respx.mock
async def test_filter_async(async_transport):
    route = respx.post("https://api.talonic.com/v1/documents/filter").mock(
        return_value=httpx.Response(200, json={"data": [], "total": 0})
    )
    await AsyncDocuments(async_transport).filter(
        conditions=[{"field": "total", "operator": "gt", "value": 0}], page=3
    )
    assert json.loads(route.calls.last.request.read())["page"] == 3


@respx.mock
async def test_list_async(async_transport):
    respx.get("https://api.talonic.com/v1/documents").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    r = await AsyncDocuments(async_transport).list()
    assert r.data == {"data": []}

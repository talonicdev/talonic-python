"""Live integration tests against api.talonic.com.

Skip by default; require --live flag and TALONIC_API_KEY in env.

Read-only by design: nothing here uploads, extracts, corrects or deletes, so a
run costs no credits and leaves the workspace untouched.
"""

import os

import pytest

from talonic import AsyncTalonic, Talonic, TalonicAuthError, TalonicNotFoundError

pytestmark = pytest.mark.live

MISSING_ID = "00000000-0000-4000-8000-000000000000"


@pytest.fixture(scope="module")
def client():
    if not os.environ.get("TALONIC_API_KEY"):
        pytest.skip("TALONIC_API_KEY not set")
    with Talonic() as c:
        yield c


def test_pricing_is_public():
    """GET /v1/pricing needs no valid key, so this runs even without one."""
    with Talonic(api_key=os.environ.get("TALONIC_API_KEY") or "tlnc_public_probe") as c:
        r = c.pricing.get()
    assert r.data["currency"] == "EUR"
    assert r.data["credits_per_eur"] > 0
    assert {"unit", "label", "credits", "eur", "free"} <= set(r.data["units"][0])


def test_invalid_key_maps_to_auth_error():
    with (
        Talonic(api_key="tlnc_invalid_live_probe", max_retries=0) as c,
        pytest.raises(TalonicAuthError) as exc,
    ):
        c.credits.get_balance()
    assert exc.value.status == 401
    assert exc.value.code == "AUTH_REQUIRED"
    assert exc.value.request_id


async def test_async_client_talks_to_the_api():
    async with AsyncTalonic(api_key="tlnc_invalid_live_probe", max_retries=0) as c:
        assert (await c.pricing.get()).data["currency"] == "EUR"
        with pytest.raises(TalonicAuthError):
            await c.schemas.list()


def test_credits_balance(client):
    r = client.credits.get_balance()
    assert r.data["balance_credits"] >= 0


def test_usage_by_function(client):
    r = client.usage.get_by_function(7)
    assert r.data["period_days"] == 7
    assert isinstance(r.data["by_function"], list)


def test_search(client):
    r = client.search("invoice", limit=3)
    assert isinstance(r.data["documents"], list)


def test_schemas_list(client):
    r = client.schemas.list()
    assert isinstance(r.data["data"], list)


def test_fields_list(client):
    r = client.fields.list(limit=3)
    assert isinstance(r.data["data"], list)
    assert len(r.data["data"]) <= 3


def test_jobs_list(client):
    assert isinstance(client.jobs.list(limit=3).data["data"], list)


def test_extractions_list(client):
    assert isinstance(client.extractions.list(limit=3).data["data"], list)


def test_documents_list_and_cursor_paging(client):
    first = client.documents.list(limit=2)
    assert len(first.data["data"]) <= 2
    cursor = first.data.get("pagination", {}).get("next_cursor")
    if cursor:
        second = client.documents.list(limit=2, cursor=cursor)
        first_ids = {d["id"] for d in first.data["data"]}
        assert first_ids.isdisjoint(d["id"] for d in second.data["data"])


def test_document_detail_and_markdown(client):
    docs = client.documents.list(limit=1, status="completed").data["data"]
    if not docs:
        pytest.skip("workspace has no completed documents")
    doc_id = docs[0]["id"]
    assert client.documents.get(doc_id).data["id"] == doc_id
    assert isinstance(client.documents.get_markdown(doc_id).data["markdown"], str)


def test_documents_filter(client):
    r = client.documents.filter(conditions=[], limit=2)
    assert isinstance(r.data["data"], list)
    assert r.data["total"] >= 0


def test_missing_document_maps_to_not_found(client):
    with pytest.raises(TalonicNotFoundError):
        client.documents.get(MISSING_ID)

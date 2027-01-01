"""Paging and accepted-job contracts, checked offline through both public clients."""

import inspect
import json
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from talonic import AsyncTalonic, Talonic, TalonicRateLimitError

# Characters that need URL encoding show whether the cursor survives the trip.
CURSOR = "b2Zmc2V0+/8=|2026-12-01T12:00:00.000Z&x=%2F"
WINDOW = {"after": "2026-12-01", "before": "2026-12-31", "order": "asc"}


@pytest.fixture(params=[Talonic, AsyncTalonic], ids=["sync", "async"])
async def connect(request):
    clients = []

    def build(handler, **options):
        client = request.param(
            api_key="test-key", transport=httpx.MockTransport(handler), **options
        )
        clients.append(client)
        return client

    yield build
    for client in clients:
        if isinstance(client, AsyncTalonic):
            await client.aclose()
        else:
            client.close()


async def answer(result):
    return await result if inspect.isawaitable(result) else result


@pytest.mark.parametrize("limit", [1, 100])
@pytest.mark.parametrize(
    ("resource", "filters"),
    [
        (
            "documents",
            {"status": "completed", "source_id": "src-1", "search": "A&B +1", **WINDOW},
        ),
        ("extractions", {"status": "completed", "document_id": "doc-1", **WINDOW}),
        ("jobs", {"status": "completed", **WINDOW}),
    ],
)
async def test_cursor_pages_until_exhausted(connect, resource, filters, limit):
    first = [f"{resource}-{n}" for n in range(limit)]
    last = [f"{resource}-last"]
    requests = []

    def handler(req):
        assert (req.method, req.url.path) == ("GET", f"/v1/{resource}")
        params = dict(req.url.params)
        requests.append(params)
        ids, following = (last, None) if params.get("cursor") == CURSOR else (first, CURSOR)
        return httpx.Response(
            200,
            json={
                "data": [{"id": item} for item in ids],
                "pagination": {
                    "total": limit + 1,
                    "limit": limit,
                    "has_more": following is not None,
                    "next_cursor": following,
                },
            },
        )

    api = getattr(connect(handler), resource)
    query = {"limit": limit, **filters}
    page = (await answer(api.list(**query))).data
    seen = [row["id"] for row in page["data"]]
    for _ in range(3):  # bounded, so a lost cursor fails instead of looping
        if page["pagination"]["next_cursor"] is None:
            break
        page = (await answer(api.list(**query, cursor=page["pagination"]["next_cursor"]))).data
        seen += [row["id"] for row in page["data"]]

    assert seen == first + last
    assert page["pagination"]["has_more"] is False
    wire = {**filters, "limit": str(limit)}
    assert requests == [wire, {**wire, "cursor": CURSOR}]


async def test_filter_pages_by_number_with_up_to_500_rows(connect):
    rows = [f"doc-{n}" for n in range(501)]
    requests = []

    def handler(req):
        assert (req.method, req.url.path) == ("POST", "/v1/documents/filter")
        assert not req.url.params
        body = json.loads(req.content)
        requests.append(body)
        start = (body["page"] - 1) * body["limit"]
        found = rows[start : start + body["limit"]]
        return httpx.Response(200, json={"data": [{"id": r} for r in found], "total": len(rows)})

    api = connect(handler).documents
    seen, sizes = [], []
    for page in (1, 2, 3):
        result = await answer(
            api.filter(
                conditions=[{"fieldId": "total", "operator": "gt", "value": 0}],
                sort={"fieldId": "total", "direction": "desc"},
                page=page,
                limit=500,
            )
        )
        seen += [row["id"] for row in result.data["data"]]
        sizes.append(len(result.data["data"]))

    assert seen == rows
    assert sizes == [500, 1, 0]
    shared = {
        "conditions": [{"fieldId": "total", "operator": "gt", "value": 0}],
        "sort": {"fieldId": "total", "direction": "desc"},
        "limit": 500,
    }
    assert requests == [{**shared, "page": page} for page in (1, 2, 3)]


@pytest.mark.parametrize(
    "headers",
    [
        {"Retry-After": "3600"},
        {
            "Retry-After": "Thu, 31 Dec 2026 13:00:00 GMT",
            "Date": "Thu, 31 Dec 2026 12:00:00 GMT",
        },
    ],
    ids=["seconds", "date"],
)
async def test_long_wait_leaves_an_accepted_job_readable(connect, monkeypatch, headers):
    sleep, async_sleep = Mock(), AsyncMock()
    monkeypatch.setattr("talonic._http.time.sleep", sleep)
    monkeypatch.setattr("talonic._http.asyncio.sleep", async_sleep)
    handler = Mock(
        side_effect=[
            httpx.Response(429, headers=headers, json={"code": "RATE_LIMITED", "message": "later"}),
            httpx.Response(200, json={"data": [{"document_id": "doc-1"}]}),
        ]
    )
    jobs = connect(handler, max_retries=3).jobs

    with pytest.raises(TalonicRateLimitError) as caught:
        await answer(jobs.get_results("job-1"))
    assert caught.value.retry_after_seconds == 3600.0
    handler.assert_called_once()
    sleep.assert_not_called()
    async_sleep.assert_not_called()

    result = await answer(jobs.get_results("job-1"))
    assert result.data["data"] == [{"document_id": "doc-1"}]
    assert [(c.args[0].method, c.args[0].url.path) for c in handler.call_args_list] == [
        ("GET", "/v1/jobs/job-1/results")
    ] * 2

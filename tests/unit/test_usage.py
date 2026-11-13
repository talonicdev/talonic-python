"""Usage resource — get_by_function. 1 op."""

import httpx
import respx

from talonic.resources.usage import AsyncUsage, Usage

USAGE = {
    "period_days": 7,
    "total_credits": 1200,
    "by_function": [{"operation_type": "page_ingest", "operations": 12, "credits": 1200}],
}


@respx.mock
def test_get_by_function_default_window_sends_no_params(sync_transport):
    route = respx.get("https://api.talonic.com/v1/usage/credits").mock(
        return_value=httpx.Response(200, json={**USAGE, "period_days": 30})
    )
    r = Usage(sync_transport).get_by_function()
    assert r.data["period_days"] == 30
    assert dict(route.calls.last.request.url.params) == {}


@respx.mock
def test_get_by_function_with_days(sync_transport):
    route = respx.get("https://api.talonic.com/v1/usage/credits").mock(
        return_value=httpx.Response(200, json=USAGE)
    )
    r = Usage(sync_transport).get_by_function(7)
    assert r.data["by_function"][0]["credits"] == 1200
    assert dict(route.calls.last.request.url.params) == {"days": "7"}


@respx.mock
async def test_get_by_function_async(async_transport):
    route = respx.get("https://api.talonic.com/v1/usage/credits").mock(
        return_value=httpx.Response(200, json=USAGE)
    )
    r = await AsyncUsage(async_transport).get_by_function(days=7)
    assert r.data["total_credits"] == 1200
    assert dict(route.calls.last.request.url.params) == {"days": "7"}

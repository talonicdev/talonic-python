"""Pricing resource — get. 1 op."""

import httpx
import respx

from talonic.resources.pricing import AsyncPricing, Pricing

CATALOG = {
    "currency": "EUR",
    "credits_per_eur": 1000,
    "multipliers": {"realtime": 1, "batch": 0.5},
    "units": [
        {
            "unit": "page_ingest",
            "label": "Document page ingestion",
            "credits": 100,
            "eur": 0.1,
            "free": False,
        }
    ],
}


@respx.mock
def test_get_sync(sync_transport):
    route = respx.get("https://api.talonic.com/v1/pricing").mock(
        return_value=httpx.Response(200, json=CATALOG)
    )
    r = Pricing(sync_transport).get()
    assert r.data["credits_per_eur"] == 1000
    assert r.data["units"][0]["unit"] == "page_ingest"
    assert route.call_count == 1


@respx.mock
async def test_get_async(async_transport):
    respx.get("https://api.talonic.com/v1/pricing").mock(
        return_value=httpx.Response(200, json=CATALOG)
    )
    r = await AsyncPricing(async_transport).get()
    assert r.data["multipliers"]["batch"] == 0.5

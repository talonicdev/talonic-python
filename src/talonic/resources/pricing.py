"""Pricing resource — get. 1 op.

`GET /v1/pricing` is the machine-readable credit catalog: fixed per-unit rates
(`units`), the credits-per-EUR conversion and processing-mode multipliers, so a
caller can predict spend before running anything.
"""

from __future__ import annotations

from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit


class Pricing:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def get(self) -> WithRateLimit[Any]:
        """Fetch the credit catalog: `currency`, `credits_per_eur`, `multipliers`, `units`."""
        return self._t.request("GET", "/v1/pricing")


class AsyncPricing:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def get(self) -> WithRateLimit[Any]:
        """Fetch the credit catalog: `currency`, `credits_per_eur`, `multipliers`, `units`."""
        return await self._t.request("GET", "/v1/pricing")

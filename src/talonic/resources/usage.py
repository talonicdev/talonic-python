"""Usage resource — get_by_function. 1 op.

`GET /v1/usage/credits` reports where the workspace's credits went over a
trailing window (`period_days`, `total_credits`, `by_function`). Complements
`credits.get_balance()`, the balance + runway view.
"""

from __future__ import annotations

from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit


def _params(days: int | None) -> dict[str, Any] | None:
    return {"days": days} if days is not None else None


class Usage:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def get_by_function(self, days: int | None = None) -> WithRateLimit[Any]:
        """Per-function credit consumption over the last `days` days (default 30, max 365)."""
        return self._t.request("GET", "/v1/usage/credits", params=_params(days))


class AsyncUsage:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def get_by_function(self, days: int | None = None) -> WithRateLimit[Any]:
        """Per-function credit consumption over the last `days` days (default 30, max 365)."""
        return await self._t.request("GET", "/v1/usage/credits", params=_params(days))

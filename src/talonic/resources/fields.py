"""Fields resource — list, get, similar. 3 ops."""

from __future__ import annotations

from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit
from talonic.resources._base import compact


class Fields:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def list(
        self,
        *,
        search: str | None = None,
        tier: int | str | None = None,
        cluster_id: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        return self._t.request(
            "GET",
            "/v1/fields",
            params=compact(
                search=search,
                tier=tier,
                cluster_id=cluster_id,
                limit=limit,
                cursor=cursor,
                order=order,
            ),
        )

    def get(self, field_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/fields/{field_id}")

    def similar(self, field_id: str) -> WithRateLimit[Any]:
        """The ten most similar fields by name embedding, nearest first."""
        return self._t.request("GET", f"/v1/fields/{field_id}/similar")


class AsyncFields:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def list(
        self,
        *,
        search: str | None = None,
        tier: int | str | None = None,
        cluster_id: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        return await self._t.request(
            "GET",
            "/v1/fields",
            params=compact(
                search=search,
                tier=tier,
                cluster_id=cluster_id,
                limit=limit,
                cursor=cursor,
                order=order,
            ),
        )

    async def get(self, field_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/fields/{field_id}")

    async def similar(self, field_id: str) -> WithRateLimit[Any]:
        """The ten most similar fields by name embedding, nearest first."""
        return await self._t.request("GET", f"/v1/fields/{field_id}/similar")

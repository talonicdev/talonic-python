"""Jobs resource — create, list, get, get_results, cancel. 5 ops."""

from __future__ import annotations

import builtins
from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit
from talonic.resources._base import compact


class Jobs:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def create(
        self,
        *,
        schema_id: str,
        document_ids: builtins.list[str] | None = None,
        name: str | None = None,
    ) -> WithRateLimit[Any]:
        """Start a batch job applying a saved schema to documents.

        Omit `document_ids` to run over every completed document in the workspace.
        """
        return self._t.request(
            "POST",
            "/v1/jobs",
            json=compact(schema_id=schema_id, document_ids=document_ids, name=name),
        )

    def list(
        self,
        *,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        """List jobs. `limit` is 1 to 100.

        Pass `pagination.next_cursor` unchanged as `cursor` with the same filters
        and order to read the next page. A null cursor marks the last page.
        """
        return self._t.request(
            "GET",
            "/v1/jobs",
            params=compact(
                status=status, after=after, before=before, limit=limit, cursor=cursor, order=order
            ),
        )

    def get(self, job_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/jobs/{job_id}")

    def get_results(self, job_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/jobs/{job_id}/results")

    def cancel(self, job_id: str) -> WithRateLimit[Any]:
        return self._t.request("POST", f"/v1/jobs/{job_id}/cancel")


class AsyncJobs:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def create(
        self,
        *,
        schema_id: str,
        document_ids: builtins.list[str] | None = None,
        name: str | None = None,
    ) -> WithRateLimit[Any]:
        """Start a batch job applying a saved schema to documents. See `Jobs.create`."""
        return await self._t.request(
            "POST",
            "/v1/jobs",
            json=compact(schema_id=schema_id, document_ids=document_ids, name=name),
        )

    async def list(
        self,
        *,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        """List jobs. See `Jobs.list` for paging."""
        return await self._t.request(
            "GET",
            "/v1/jobs",
            params=compact(
                status=status, after=after, before=before, limit=limit, cursor=cursor, order=order
            ),
        )

    async def get(self, job_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/jobs/{job_id}")

    async def get_results(self, job_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/jobs/{job_id}/results")

    async def cancel(self, job_id: str) -> WithRateLimit[Any]:
        return await self._t.request("POST", f"/v1/jobs/{job_id}/cancel")

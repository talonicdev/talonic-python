"""Extractions resource — list, get, get_data (dict or csv), patch. 4 ops.

`get_data` has two return modes:
- default: JSON dict, returned as WithRateLimit[dict[str, Any]]
- format="csv": raw CSV string, returned as str (no rate-limit wrapping; mirrors @talonic/node).
"""

from __future__ import annotations

import builtins
from collections.abc import Mapping
from typing import Any, Literal, overload

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit
from talonic.errors import TalonicValidationError
from talonic.resources._base import compact

Corrections = Mapping[str, Any] | builtins.list[Mapping[str, Any]]


def _corrections_body(corrections: Corrections) -> dict[str, Any]:
    """Build the PATCH body: a flat map of field name → corrected value.

    Accepts that map directly, or @talonic/node's list form
    `[{"field": "vendor_name", "value": "Acme"}]`, which is flattened.
    """
    if isinstance(corrections, Mapping):
        body = dict(corrections)
    else:
        body = {}
        for item in corrections:
            if "field" not in item or "value" not in item:
                raise TalonicValidationError(
                    message="Each correction needs a `field` and a `value`.",
                    code="INVALID_CORRECTION",
                )
            body[str(item["field"])] = item["value"]
    if not body:
        raise TalonicValidationError(
            message="patch() needs at least one correction.", code="INVALID_CORRECTION"
        )
    return body


class Extractions:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def list(
        self,
        *,
        document_id: str | None = None,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        return self._t.request(
            "GET",
            "/v1/extractions",
            params=compact(
                document_id=document_id,
                status=status,
                after=after,
                before=before,
                limit=limit,
                cursor=cursor,
                order=order,
            ),
        )

    def get(self, extraction_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/extractions/{extraction_id}")

    @overload
    def get_data(self, extraction_id: str) -> WithRateLimit[dict[str, Any]]: ...
    @overload
    def get_data(self, extraction_id: str, *, format: Literal["csv"]) -> str: ...
    def get_data(
        self, extraction_id: str, *, format: Literal["csv"] | None = None
    ) -> WithRateLimit[Any] | str:
        if format == "csv":
            result = self._t.request(
                "GET", f"/v1/extractions/{extraction_id}/data", params={"format": "csv"}
            )
            return str(result.data)
        return self._t.request("GET", f"/v1/extractions/{extraction_id}/data")

    def patch(self, extraction_id: str, *, corrections: Corrections) -> WithRateLimit[Any]:
        """Correct extracted values: `corrections={"vendor_name": "Acme Ltd."}`.

        Corrected fields are locked at confidence 1.0. Fields the platform
        withholds (reviewed or held for approval) come back in `cells_skipped`.
        """
        return self._t.request(
            "PATCH",
            f"/v1/extractions/{extraction_id}/data",
            json=_corrections_body(corrections),
        )


class AsyncExtractions:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def list(
        self,
        *,
        document_id: str | None = None,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
    ) -> WithRateLimit[Any]:
        return await self._t.request(
            "GET",
            "/v1/extractions",
            params=compact(
                document_id=document_id,
                status=status,
                after=after,
                before=before,
                limit=limit,
                cursor=cursor,
                order=order,
            ),
        )

    async def get(self, extraction_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/extractions/{extraction_id}")

    @overload
    async def get_data(self, extraction_id: str) -> WithRateLimit[dict[str, Any]]: ...
    @overload
    async def get_data(self, extraction_id: str, *, format: Literal["csv"]) -> str: ...
    async def get_data(
        self, extraction_id: str, *, format: Literal["csv"] | None = None
    ) -> WithRateLimit[Any] | str:
        if format == "csv":
            result = await self._t.request(
                "GET", f"/v1/extractions/{extraction_id}/data", params={"format": "csv"}
            )
            return str(result.data)
        return await self._t.request("GET", f"/v1/extractions/{extraction_id}/data")

    async def patch(self, extraction_id: str, *, corrections: Corrections) -> WithRateLimit[Any]:
        """Correct extracted values. See `Extractions.patch`."""
        return await self._t.request(
            "PATCH",
            f"/v1/extractions/{extraction_id}/data",
            json=_corrections_body(corrections),
        )

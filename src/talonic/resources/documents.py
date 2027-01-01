"""Documents resource — list, get, get_markdown, re_extract, delete, filter. 6 ops."""

from __future__ import annotations

import builtins
from collections.abc import Mapping
from typing import Any

from talonic._http import AsyncTransport, SyncTransport
from talonic._types.rate_limit import WithRateLimit
from talonic.errors import TalonicValidationError
from talonic.resources._base import compact


def _field_ref(ref: Mapping[str, Any], context: str) -> str:
    """Resolve the field a filter condition / sort refers to.

    Accepts `fieldId` (the wire name), `field_id` (Pythonic alias) or `field`
    (a field name), in that order — the API takes all of them as `fieldId`.
    """
    value = ref.get("fieldId") or ref.get("field_id") or ref.get("field")
    if not value:
        raise TalonicValidationError(
            message=f"Each {context} needs either `field` (name) or `fieldId`.",
            code="MISSING_FIELD_REFERENCE",
        )
    return str(value)


def _shape_condition(cond: Mapping[str, Any]) -> dict[str, Any]:
    if "operator" not in cond:
        raise TalonicValidationError(
            message="Each filter condition needs an `operator` (e.g. 'eq', 'contains').",
            code="MISSING_OPERATOR",
        )
    shaped: dict[str, Any] = {
        "fieldId": _field_ref(cond, "filter condition"),
        "operator": cond["operator"],
    }
    if cond.get("value") is not None:
        shaped["value"] = cond["value"]
    value_to = cond.get("valueTo", cond.get("value_to"))
    if value_to is not None:
        shaped["valueTo"] = value_to
    return shaped


def _filter_body(
    *,
    conditions: builtins.list[Mapping[str, Any]],
    sort: Mapping[str, Any] | None,
    search: str | None,
    page: int | None,
    limit: int | None,
    source_connection_id: str | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"conditions": [_shape_condition(c) for c in conditions]}
    if search is not None:
        body["search"] = search
    if sort is not None:
        body["sort"] = {
            "fieldId": _field_ref(sort, "filter sort"),
            "direction": sort.get("direction", "asc"),
        }
    if page is not None:
        body["page"] = page
    if limit is not None:
        body["limit"] = limit
    if source_connection_id is not None:
        # The wire name is `source_id`; the parameter keeps @talonic/node's name.
        body["source_id"] = source_connection_id
    return body


class Documents:
    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def list(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
        status: str | None = None,
        source_id: str | None = None,
        search: str | None = None,
        after: str | None = None,
        before: str | None = None,
    ) -> WithRateLimit[Any]:
        """List documents, newest first. `limit` is 1 to 100.

        Pass `pagination.next_cursor` unchanged as `cursor` with the same filters
        and order to read the next page. A null cursor marks the last page.
        """
        return self._t.request(
            "GET",
            "/v1/documents",
            params=compact(
                limit=limit,
                cursor=cursor,
                order=order,
                status=status,
                source_id=source_id,
                search=search,
                after=after,
                before=before,
            ),
        )

    def get(self, document_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/documents/{document_id}")

    def get_markdown(self, document_id: str) -> WithRateLimit[Any]:
        return self._t.request("GET", f"/v1/documents/{document_id}/markdown")

    def re_extract(self, document_id: str) -> WithRateLimit[Any]:
        """Re-run extraction for a document. Returns immediately with status `processing`."""
        return self._t.request("POST", f"/v1/documents/{document_id}/re-extract")

    def delete(self, document_id: str) -> WithRateLimit[Any]:
        return self._t.request("DELETE", f"/v1/documents/{document_id}")

    def filter(
        self,
        *,
        conditions: builtins.list[Mapping[str, Any]],
        sort: Mapping[str, Any] | None = None,
        search: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        source_connection_id: str | None = None,
    ) -> WithRateLimit[Any]:
        """Filter documents by extracted field values.

        Each condition is `{"field": <name> | "fieldId": <id>, "operator": ..., "value": ...}`
        (`valueTo` for `between`). Pagination is page-based: `page` is 1-based,
        `limit` up to 500. The matches are in `.data["data"]`, the count in `.data["total"]`.
        """
        return self._t.request(
            "POST",
            "/v1/documents/filter",
            json=_filter_body(
                conditions=conditions,
                sort=sort,
                search=search,
                page=page,
                limit=limit,
                source_connection_id=source_connection_id,
            ),
        )


class AsyncDocuments:
    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def list(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        order: str | None = None,
        status: str | None = None,
        source_id: str | None = None,
        search: str | None = None,
        after: str | None = None,
        before: str | None = None,
    ) -> WithRateLimit[Any]:
        """List documents, newest first. See `Documents.list` for paging."""
        return await self._t.request(
            "GET",
            "/v1/documents",
            params=compact(
                limit=limit,
                cursor=cursor,
                order=order,
                status=status,
                source_id=source_id,
                search=search,
                after=after,
                before=before,
            ),
        )

    async def get(self, document_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/documents/{document_id}")

    async def get_markdown(self, document_id: str) -> WithRateLimit[Any]:
        return await self._t.request("GET", f"/v1/documents/{document_id}/markdown")

    async def re_extract(self, document_id: str) -> WithRateLimit[Any]:
        """Re-run extraction for a document. Returns immediately with status `processing`."""
        return await self._t.request("POST", f"/v1/documents/{document_id}/re-extract")

    async def delete(self, document_id: str) -> WithRateLimit[Any]:
        return await self._t.request("DELETE", f"/v1/documents/{document_id}")

    async def filter(
        self,
        *,
        conditions: builtins.list[Mapping[str, Any]],
        sort: Mapping[str, Any] | None = None,
        search: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        source_connection_id: str | None = None,
    ) -> WithRateLimit[Any]:
        """Filter documents by extracted field values. See `Documents.filter`."""
        return await self._t.request(
            "POST",
            "/v1/documents/filter",
            json=_filter_body(
                conditions=conditions,
                sort=sort,
                search=search,
                page=page,
                limit=limit,
                source_connection_id=source_connection_id,
            ),
        )

"""Talonic + AsyncTalonic — the user-facing entry points.

Wires the SyncTransport / AsyncTransport into the resource classes and
exposes top-level extract() + search() methods.
"""

from __future__ import annotations

import json as _json
import os
from pathlib import Path
from typing import Any

import httpx

from talonic._config import TalonicConfig
from talonic._http import AsyncTransport, SyncTransport
from talonic._types.extract_input import ExtractInputError, normalize_extract_input
from talonic._types.rate_limit import WithRateLimit
from talonic.resources._base import is_operation_key
from talonic.resources.credits import AsyncCredits, Credits
from talonic.resources.documents import AsyncDocuments, Documents
from talonic.resources.extractions import AsyncExtractions, Extractions
from talonic.resources.fields import AsyncFields, Fields
from talonic.resources.jobs import AsyncJobs, Jobs
from talonic.resources.pricing import AsyncPricing, Pricing
from talonic.resources.schemas import AsyncSchemas, Schemas
from talonic.resources.usage import AsyncUsage, Usage
from talonic.resources.webhooks import AsyncWebhooks, Webhooks


def _normalize_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """If `properties` is present but `required` is not, fill required with all property keys.

    Mirrors @talonic/node's autoPopulateRequired guardrail.
    """
    if "properties" in schema and "required" not in schema:
        schema = {**schema, "required": list(schema["properties"].keys())}
    return schema


# One multipart part: (field name, (filename | None, content, content type | None)).
_Part = tuple[str, tuple[str | None, bytes | str, str | None]]


def _field(name: str, value: str) -> _Part:
    """A plain (non-file) multipart form field."""
    return (name, (None, value, None))


def _validate_operation_key(key: str | None) -> None:
    # Validate before reading a file. Never trim a key or silently send an unkeyed upload.
    if key is not None and not is_operation_key(key):
        raise ExtractInputError(
            "idempotency_key must contain 1 to 64 visible ASCII characters without spaces."
        )


def _build_extract_multipart(
    *,
    file_path: str | None,
    file_url: str | None,
    file_data: bytes | None,
    filename: str | None,
    content_type: str | None,
    document_id: str | None,
    schema: dict[str, Any] | str | None,
    schema_id: str | None,
    instructions: str | None,
    options: dict[str, Any] | None,
    include_markdown: bool,
    include_provenance: bool,
) -> list[_Part]:
    """Build the multipart form for POST /v1/extract.

    The endpoint is multipart-only: every field is a string (`schema` and
    `options` are JSON strings, booleans are the literals "true"/"false"),
    exactly as @talonic/node sends them.
    """
    source = normalize_extract_input(
        file_data=file_data,
        filename=filename,
        file_path=file_path,
        file_url=file_url,
        document_id=document_id,
    )
    if schema is None and schema_id is None:
        raise ExtractInputError("extract() requires either a `schema` or `schema_id`.")
    if schema is not None and schema_id is not None:
        raise ExtractInputError("extract() accepts `schema` or `schema_id`, not both.")

    parts: list[_Part] = []
    if "file_path" in source:
        path = Path(source["file_path"])
        parts.append(
            ("file", (path.name, path.read_bytes(), content_type or _guess_content_type(path.name)))
        )
    elif "file_data" in source:
        name = source["filename"]
        parts.append(
            ("file", (name, source["file_data"], content_type or _guess_content_type(name)))
        )
    elif "file_url" in source:
        parts.append(_field("file_url", source["file_url"]))
    else:
        parts.append(_field("document_id", source["document_id"]))

    if schema is not None:
        parts.append(
            _field(
                "schema",
                schema if isinstance(schema, str) else _json.dumps(_normalize_schema(schema)),
            )
        )
    if schema_id is not None:
        parts.append(_field("schema_id", schema_id))
    if instructions is not None:
        parts.append(_field("instructions", instructions))
    if include_markdown:
        parts.append(_field("include_markdown", "true"))
    if include_provenance:
        parts.append(_field("include_provenance", "true"))
    if options is not None:
        parts.append(_field("options", _json.dumps(options)))
    return parts


# Extension → MIME type. The API rejects uploads whose part content type is not on its
# allow-list, so this must not depend on the host's mimetypes database (same table as
# @talonic/node).
_MIME_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "xlsm": "application/vnd.ms-excel.sheet.macroEnabled.12",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "ppt": "application/vnd.ms-powerpoint",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
    "json": "application/json",
    "xml": "application/xml",
    "html": "text/html",
    "htm": "text/html",
    "eml": "message/rfc822",
    "msg": "application/vnd.ms-outlook",
    "zip": "application/zip",
}


def _guess_content_type(filename: str) -> str:
    _, dot, ext = filename.rpartition(".")
    if not dot or not ext:
        return "application/octet-stream"
    return _MIME_TYPES.get(ext.lower(), "application/octet-stream")


class Talonic:
    """Sync entry point. Use as a context manager or call close() manually."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 3,
        extract_timeout: float = 300.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._config = TalonicConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            extract_timeout=extract_timeout,
            transport=transport,
        )
        self._transport = SyncTransport(self._config)
        self.documents = Documents(self._transport)
        self.extractions = Extractions(self._transport)
        self.fields = Fields(self._transport)
        self.jobs = Jobs(self._transport)
        self.schemas = Schemas(self._transport)
        self.credits = Credits(self._transport)
        self.pricing = Pricing(self._transport)
        self.usage = Usage(self._transport)
        self.webhooks = Webhooks(self._transport)

    def __enter__(self) -> Talonic:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._transport.close()

    def extract(
        self,
        *,
        file_path: str | os.PathLike[str] | None = None,
        file_url: str | None = None,
        file_data: bytes | None = None,
        filename: str | None = None,
        content_type: str | None = None,
        document_id: str | None = None,
        schema: dict[str, Any] | str | None = None,
        schema_id: str | None = None,
        instructions: str | None = None,
        options: dict[str, Any] | None = None,
        include_markdown: bool = False,
        include_provenance: bool = False,
        idempotency_key: str | None = None,
    ) -> WithRateLimit[Any]:
        """Extract structured data from one document.

        Provide exactly one source (`file_path`, `file_data` + `filename`,
        `file_url` or `document_id`) and either an inline JSON `schema` or a
        saved `schema_id`. The payload is in `.data` (`.data["data"]` holds the
        extracted values, `.data["confidence"]` the per-field confidence).

        Each attempt uses `extract_timeout` (300 seconds by default). Without
        a key, only rate limits and connection failures before sending can retry.
        For recovery after a lost reply, save a unique `idempotency_key` before
        the first call. Reuse it only for the same document, schema and options.
        A key is 1 to 64 visible ASCII characters without spaces.
        """
        _validate_operation_key(idempotency_key)
        parts = _build_extract_multipart(
            file_path=os.fspath(file_path) if file_path is not None else None,
            file_url=file_url,
            file_data=file_data,
            filename=filename,
            content_type=content_type,
            document_id=document_id,
            schema=schema,
            schema_id=schema_id,
            instructions=instructions,
            options=options,
            include_markdown=include_markdown,
            include_provenance=include_provenance,
        )
        return self._transport.request(
            "POST",
            "/v1/extract",
            files=parts,
            timeout=self._config.extract_timeout,
            idempotency_key=idempotency_key,
            resend_if_unsure=idempotency_key is not None,
        )

    def search(self, query: str, *, limit: int | None = None) -> WithRateLimit[Any]:
        """Omnisearch across documents, field values, sources, schemas and fields."""
        params: dict[str, Any] = {"q": query}
        if limit is not None:
            params["limit"] = limit
        return self._transport.request("GET", "/v1/search", params=params)


class AsyncTalonic:
    """Async entry point. Use as an async context manager."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 3,
        extract_timeout: float = 300.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = TalonicConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            extract_timeout=extract_timeout,
            transport=transport,
        )
        self._transport = AsyncTransport(self._config)
        self.documents = AsyncDocuments(self._transport)
        self.extractions = AsyncExtractions(self._transport)
        self.fields = AsyncFields(self._transport)
        self.jobs = AsyncJobs(self._transport)
        self.schemas = AsyncSchemas(self._transport)
        self.credits = AsyncCredits(self._transport)
        self.pricing = AsyncPricing(self._transport)
        self.usage = AsyncUsage(self._transport)
        self.webhooks = AsyncWebhooks(self._transport)

    async def __aenter__(self) -> AsyncTalonic:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._transport.aclose()

    async def extract(
        self,
        *,
        file_path: str | os.PathLike[str] | None = None,
        file_url: str | None = None,
        file_data: bytes | None = None,
        filename: str | None = None,
        content_type: str | None = None,
        document_id: str | None = None,
        schema: dict[str, Any] | str | None = None,
        schema_id: str | None = None,
        instructions: str | None = None,
        options: dict[str, Any] | None = None,
        include_markdown: bool = False,
        include_provenance: bool = False,
        idempotency_key: str | None = None,
    ) -> WithRateLimit[Any]:
        """Extract structured data from one document.

        Provide exactly one source (`file_path`, `file_data` + `filename`,
        `file_url` or `document_id`) and either an inline JSON `schema` or a
        saved `schema_id`. The payload is in `.data` (`.data["data"]` holds the
        extracted values, `.data["confidence"]` the per-field confidence).

        Each attempt uses `extract_timeout` (300 seconds by default). Without
        a key, only rate limits and connection failures before sending can retry.
        For recovery after a lost reply, save a unique `idempotency_key` before
        the first call. Reuse it only for the same document, schema and options.
        A key is 1 to 64 visible ASCII characters without spaces.
        """
        _validate_operation_key(idempotency_key)
        parts = _build_extract_multipart(
            file_path=os.fspath(file_path) if file_path is not None else None,
            file_url=file_url,
            file_data=file_data,
            filename=filename,
            content_type=content_type,
            document_id=document_id,
            schema=schema,
            schema_id=schema_id,
            instructions=instructions,
            options=options,
            include_markdown=include_markdown,
            include_provenance=include_provenance,
        )
        return await self._transport.request(
            "POST",
            "/v1/extract",
            files=parts,
            timeout=self._config.extract_timeout,
            idempotency_key=idempotency_key,
            resend_if_unsure=idempotency_key is not None,
        )

    async def search(self, query: str, *, limit: int | None = None) -> WithRateLimit[Any]:
        params: dict[str, Any] = {"q": query}
        if limit is not None:
            params["limit"] = limit
        return await self._transport.request("GET", "/v1/search", params=params)

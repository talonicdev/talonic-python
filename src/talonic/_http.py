"""HTTP transport for the Talonic SDK.

BaseTransport holds pure, side-effect-free helpers shared between
SyncTransport and AsyncTransport: header building, retry-decision logic,
exponential backoff with jitter, header parsing.
"""

from __future__ import annotations

import asyncio
import json as _json_module
import math
import random
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Any, cast

import httpx

from talonic._config import TalonicConfig
from talonic._types.cost import parse_cost
from talonic._types.rate_limit import WithRateLimit, parse_rate_limit
from talonic._version import __version__
from talonic.errors import (
    TalonicError,
    TalonicNetworkError,
    TalonicRateLimitError,
    TalonicServerError,
    TalonicTimeoutError,
    TalonicValidationError,
    classify_http_error,
)

_USER_AGENT = f"talonic-python/{__version__} httpx/{httpx.__version__}"
_BACKOFF_CAP_SECONDS = 16.0
_BACKOFF_BASE_SECONDS = 0.5
# A longer wait is the caller's decision, never a silent sleep inside a request.
_RETRY_AFTER_CAP_SECONDS = 60.0


class BaseTransport:
    """Pure helpers shared between sync + async transports.

    Subclasses provide the actual `request()` method that does I/O.
    """

    def __init__(self, config: TalonicConfig) -> None:
        self._config = config

    def _build_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._config.api_key}",
            "User-Agent": _USER_AGENT,
            "Accept": "application/json",
        }

    def _should_retry_status(
        self,
        status: int,
        body: dict[str, Any] | None,
        resend_if_unsure: bool = True,
        *,
        keyed: bool = False,
    ) -> bool:
        """A gateway can return any 5xx, including 503, after the upload arrived."""
        if body is not None:
            nested = body.get("error")
            if body.get("retryable") is False or (
                isinstance(nested, dict) and nested.get("retryable") is False
            ):
                return False
        if status == 409:
            return keyed and _error_code(body or {}) == "idempotency_request_in_progress"
        return status == 429 or (resend_if_unsure and 500 <= status <= 504)

    def _should_retry_attempt(self, attempt: int) -> bool:
        """Attempt 0 is the first request; we retry up to max_retries times."""
        return attempt < self._config.max_retries

    def _may_resend_after_failure(self, exc: httpx.TransportError, resend_if_unsure: bool) -> bool:
        """Whether a request that failed without an answer may be sent again.

        Unkeyed uploads pass `resend_if_unsure=False`: once the
        request is on the wire the server may still be processing it, and a second
        send would upload the document twice. A failure to connect (or to get a
        free connection) means nothing was sent, so that is always safe to retry.
        """
        return resend_if_unsure or isinstance(
            exc, httpx.ConnectError | httpx.ConnectTimeout | httpx.PoolTimeout
        )

    def _backoff_delay(self, attempt: int) -> float:
        """Exponential backoff with full jitter, capped at _BACKOFF_CAP_SECONDS."""
        ceiling = min(_BACKOFF_BASE_SECONDS * (2**attempt), _BACKOFF_CAP_SECONDS)
        return random.uniform(0, ceiling)

    def _retry_after_seconds(self, headers: httpx.Headers) -> float | None:
        """Read the requested delay in seconds, sent as a number or an HTTP date."""
        return _parse_retry_after(headers)

    def _retry_delay(self, headers: httpx.Headers, attempt: int) -> float | None:
        """Seconds until the next attempt, or None when the API asks for more than the cap."""
        asked = self._retry_after_seconds(headers)
        if asked is not None and asked > _RETRY_AFTER_CAP_SECONDS:
            return None
        return asked if asked is not None else self._backoff_delay(attempt)


def _seconds(raw: str) -> float | None:
    """A finite, non-negative number of seconds; anything else is None."""
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _http_date(raw: str) -> float | None:
    """Epoch seconds from an HTTP date, or None when it cannot be read."""
    try:
        moment = parsedate_to_datetime(raw)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    except (IndexError, OverflowError, TypeError, ValueError):
        return None


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    """Seconds the API asked the caller to wait, or None without a usable value.

    A date is measured from the response's own `Date` header when present, so a
    wrong local clock cannot shorten the wait. A date that has passed returns
    None and the caller falls back to backoff.
    """
    raw = headers.get("Retry-After", "")
    seconds = _seconds(raw)
    if seconds is not None:
        return seconds
    until = _http_date(raw)
    if until is None:
        return None
    sent_at = _http_date(headers.get("Date", ""))
    wait = until - (sent_at if sent_at is not None else time.time())
    return wait if wait > 0 else None


def _json_object(response: httpx.Response) -> dict[str, Any]:
    """Decode a response body as a JSON object; anything else yields an empty dict."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _parse_success(response: httpx.Response) -> Any:  # noqa: ANN401
    """Decode a 2xx body: JSON when the API sends JSON, raw text otherwise (e.g. CSV)."""
    if not response.content:
        return {}
    content_type = response.headers.get("content-type", "").lower()
    if content_type.startswith("text/"):
        return response.text
    try:
        return response.json()
    except ValueError:
        return response.text


def _error_code(body: dict[str, Any]) -> str:
    """Use the same wire code for deciding a retry and reporting the final error."""
    nested = body.get("error")
    source = nested if isinstance(nested, dict) else body
    code = source.get("code")
    if isinstance(code, str) and code:
        return code
    return nested if isinstance(nested, str) else ""


def _build_error(response: httpx.Response) -> TalonicError:
    """Map an HTTP response to the right TalonicError subclass.

    Understands the flat production shape (`{code, message, request_id, ...}`),
    the nested reference shape (`{error: {code, message, ...}}`) and the
    endpoint-level shape (`{error: "missing_document", message: "..."}`).
    """
    body = _json_object(response)
    nested = body.get("error")
    source: dict[str, Any] = nested if isinstance(nested, dict) else body

    raw_message = source.get("message")
    if isinstance(raw_message, list):
        message = "; ".join(str(m) for m in raw_message)
    elif isinstance(raw_message, str) and raw_message:
        message = raw_message
    else:
        message = response.text or response.reason_phrase or f"HTTP {response.status_code}"

    code = _error_code(body)
    request_id = (
        source.get("request_id") or body.get("request_id") or response.headers.get("x-request-id")
    )

    cls = classify_http_error(response.status_code)
    kwargs: dict[str, Any] = {
        "message": message,
        "status": response.status_code,
        "code": code,
        "request_id": request_id if isinstance(request_id, str) else None,
    }
    if cls is TalonicRateLimitError:
        kwargs["rate_limit"] = parse_rate_limit(response.headers)
    if cls is TalonicValidationError and response.status_code == 409:
        kwargs["retry_after_seconds"] = _parse_retry_after(response.headers)
        if code == "idempotent_result_unavailable":
            document_id = source.get("document_id") or body.get("document_id")
            if isinstance(document_id, str) and document_id:
                kwargs["document_id"] = document_id
    if cls in (TalonicRateLimitError, TalonicServerError):
        kwargs["retry_after_seconds"] = _parse_retry_after(response.headers)
    return cls(**kwargs)


class SyncTransport(BaseTransport):
    """Sync HTTP transport built on httpx.Client."""

    def __init__(self, config: TalonicConfig) -> None:
        super().__init__(config)
        self._client = httpx.Client(
            base_url=config.base_url or "",
            timeout=config.timeout,
            headers=self._build_headers(),
            transport=config.transport,
        )

    def __enter__(self) -> SyncTransport:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        files: Any = None,  # noqa: ANN401 — httpx multipart: mapping or list of tuples
        data: dict[str, Any] | None = None,
        timeout: float | None = None,
        resend_if_unsure: bool = True,
        idempotency_key: str | None = None,
    ) -> WithRateLimit[Any]:
        # Serialize JSON manually so we control formatting (spaces after separators).
        content: bytes | None = None
        extra_headers: dict[str, str] = {}
        if idempotency_key is not None:
            extra_headers["Idempotency-Key"] = idempotency_key
        if json is not None:
            content = _json_module.dumps(json).encode()
            extra_headers["Content-Type"] = "application/json"
        attempt = 0
        last_exc: TalonicError | None = None
        while True:
            try:
                response = self._client.request(
                    method,
                    path,
                    params=params,
                    content=content,
                    files=files,
                    data=data,
                    headers=extra_headers if extra_headers else None,
                    timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT,
                )
            except httpx.TimeoutException as exc:
                last_exc = TalonicTimeoutError(message=str(exc), code="TIMEOUT")
                if not self._may_resend_after_failure(exc, resend_if_unsure):
                    raise last_exc from exc
            except (httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                if (
                    isinstance(exc, httpx.RemoteProtocolError)
                    and path != "/v1/extract"
                    and idempotency_key is None
                ):
                    raise
                last_exc = TalonicNetworkError(message=str(exc), code="NETWORK")
                if not self._may_resend_after_failure(exc, resend_if_unsure):
                    raise last_exc from exc
            else:
                if response.status_code < 400:
                    return WithRateLimit(
                        data=_parse_success(response),
                        rate_limit=parse_rate_limit(response.headers),
                        cost=parse_cost(response.headers),
                    )
                body = _json_object(response)
                if self._should_retry_status(
                    response.status_code, body, resend_if_unsure, keyed=idempotency_key is not None
                ) and self._should_retry_attempt(attempt):
                    delay = self._retry_delay(response.headers, attempt)
                    if delay is not None:
                        time.sleep(delay)
                        attempt += 1
                        continue
                raise _build_error(response)

            # Network/timeout fall-through:
            if self._should_retry_attempt(attempt):
                time.sleep(self._backoff_delay(attempt))
                attempt += 1
                continue
            raise cast(TalonicError, last_exc)


class AsyncTransport(BaseTransport):
    """Async HTTP transport built on httpx.AsyncClient. Mirrors SyncTransport semantics exactly."""

    def __init__(self, config: TalonicConfig) -> None:
        super().__init__(config)
        self._client = httpx.AsyncClient(
            base_url=config.base_url or "",
            timeout=config.timeout,
            headers=self._build_headers(),
            transport=config.transport,
        )

    async def __aenter__(self) -> AsyncTransport:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        files: Any = None,  # noqa: ANN401 — httpx multipart: mapping or list of tuples
        data: dict[str, Any] | None = None,
        timeout: float | None = None,
        resend_if_unsure: bool = True,
        idempotency_key: str | None = None,
    ) -> WithRateLimit[Any]:
        # Serialize JSON manually so we control formatting (spaces after separators).
        content: bytes | None = None
        extra_headers: dict[str, str] = {}
        if idempotency_key is not None:
            extra_headers["Idempotency-Key"] = idempotency_key
        if json is not None:
            content = _json_module.dumps(json).encode()
            extra_headers["Content-Type"] = "application/json"
        attempt = 0
        last_exc: TalonicError | None = None
        while True:
            try:
                response = await self._client.request(
                    method,
                    path,
                    params=params,
                    content=content,
                    files=files,
                    data=data,
                    headers=extra_headers if extra_headers else None,
                    timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT,
                )
            except httpx.TimeoutException as exc:
                last_exc = TalonicTimeoutError(message=str(exc), code="TIMEOUT")
                if not self._may_resend_after_failure(exc, resend_if_unsure):
                    raise last_exc from exc
            except (httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                if (
                    isinstance(exc, httpx.RemoteProtocolError)
                    and path != "/v1/extract"
                    and idempotency_key is None
                ):
                    raise
                last_exc = TalonicNetworkError(message=str(exc), code="NETWORK")
                if not self._may_resend_after_failure(exc, resend_if_unsure):
                    raise last_exc from exc
            else:
                if response.status_code < 400:
                    return WithRateLimit(
                        data=_parse_success(response),
                        rate_limit=parse_rate_limit(response.headers),
                        cost=parse_cost(response.headers),
                    )
                body = _json_object(response)
                if self._should_retry_status(
                    response.status_code, body, resend_if_unsure, keyed=idempotency_key is not None
                ) and self._should_retry_attempt(attempt):
                    delay = self._retry_delay(response.headers, attempt)
                    if delay is not None:
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue
                raise _build_error(response)

            # Network/timeout fall-through:
            if self._should_retry_attempt(attempt):
                await asyncio.sleep(self._backoff_delay(attempt))
                attempt += 1
                continue
            raise cast(TalonicError, last_exc)

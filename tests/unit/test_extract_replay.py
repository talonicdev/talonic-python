"""Verify extraction retries at the HTTP boundary without uploading a document."""

from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from talonic import (
    AsyncTalonic,
    Talonic,
    TalonicNetworkError,
    TalonicServerError,
    TalonicValidationError,
)

KEY = "a" * 64
BUSY = "idempotency_request_in_progress"
MISSING = "idempotent_result_unavailable"
INVOICE = {
    "file_data": b"sample invoice",
    "filename": "invoice.pdf",
    "schema": {"type": "object", "properties": {"total": {"type": "number"}}},
}


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def upload(request, monkeypatch):
    sleeps = AsyncMock() if request.param else Mock()
    monkeypatch.setattr(
        "talonic._http.asyncio.sleep" if request.param else "talonic._http.time.sleep", sleeps
    )

    async def run(handler, *, key=KEY, retries=1):
        options = {
            "api_key": "test-key",
            "max_retries": retries,
            "transport": httpx.MockTransport(handler),
        }
        if request.param:
            async with AsyncTalonic(**options) as client:
                return await client.extract(**INVOICE, idempotency_key=key)
        with Talonic(**options) as client:
            return client.extract(**INVOICE, idempotency_key=key)

    return run, sleeps


@pytest.mark.parametrize("failure", ["ReadTimeout", "RemoteProtocolError", "WriteError", "503"])
async def test_same_file_and_key_on_every_attempt(upload, failure):
    run, sleeps = upload
    seen = []

    def handler(req):
        assert req.headers.get_list("Idempotency-Key") == [KEY]
        assert req.content.count(b"sample invoice") == 1
        assert KEY.encode() not in req.content
        seen.append(req.url.path)
        if len(seen) == 1:
            if failure == "503":
                return httpx.Response(503, headers={"Retry-After": "0"})
            raise getattr(httpx, failure)("reply lost", request=req)
        return httpx.Response(202, json={"status": "processing"})

    result = await run(handler)
    assert result.data == {"status": "processing"}
    assert seen == ["/v1/extract"] * 2
    sleeps.assert_called_once()


@pytest.mark.parametrize("failure", ["RemoteProtocolError", "503"])
async def test_unkeyed_upload_stops_on_ambiguous_failure(upload, failure):
    run, sleeps = upload
    seen = []

    def handler(req):
        seen.append(req.headers.get("Idempotency-Key"))
        if failure == "503":
            return httpx.Response(503, json={"retryable": True})
        raise httpx.RemoteProtocolError("reply lost", request=req)

    with pytest.raises(TalonicServerError if failure == "503" else TalonicNetworkError):
        await run(handler, key=None)
    assert seen == [None]
    sleeps.assert_not_called()


@pytest.mark.parametrize("body", [{"error": BUSY}, {"error": {"code": BUSY}}, {"code": BUSY}])
async def test_wait_for_the_same_operation(upload, body):
    run, sleeps = upload
    seen = []

    def handler(req):
        seen.append(req.headers["Idempotency-Key"])
        if len(seen) == 1:
            return httpx.Response(409, headers={"Retry-After": "2"}, json=body)
        return httpx.Response(200, json={"status": "complete"})

    assert (await run(handler)).data["status"] == "complete"
    assert seen == [KEY, KEY]
    sleeps.assert_called_once_with(2)


@pytest.mark.parametrize(
    ("body", "key", "delay", "retries"),
    [
        ({"code": BUSY}, None, "1", 1),
        ({"code": BUSY}, KEY, "1", 0),
        ({"code": BUSY}, KEY, "61", 1),
        ({"error": "conflict"}, KEY, "1", 1),
        ({"error": {"code": BUSY}, "retryable": False}, KEY, "1", 1),
        ({"error": {"code": BUSY, "retryable": False}}, KEY, "1", 1),
    ],
)
async def test_conflicts_that_cannot_retry(upload, body, key, delay, retries):
    run, sleeps = upload
    handler = Mock(return_value=httpx.Response(409, headers={"Retry-After": delay}, json=body))
    with pytest.raises(TalonicValidationError) as error:
        await run(handler, key=key, retries=retries)
    assert error.value.retry_after_seconds == float(delay)
    handler.assert_called_once()
    sleeps.assert_not_called()


async def test_missing_result_returns_the_ids_without_repeating(upload):
    run, sleeps = upload
    failure = {"code": MISSING, "request_id": "req_1", "document_id": "doc_1"}
    handler = Mock(return_value=httpx.Response(409, json=failure))
    with pytest.raises(TalonicValidationError) as error:
        await run(handler)
    assert error.value.code == MISSING
    assert error.value.request_id == "req_1"
    assert error.value.document_id == "doc_1"
    handler.assert_called_once()
    sleeps.assert_not_called()


@pytest.mark.parametrize("bad_key", ["", " ", "a b", "a\r\nb", "é", "x" * 65, 123])
async def test_bad_keys_stop_before_sending(upload, bad_key):
    run, _ = upload
    handler = Mock()
    with pytest.raises(TalonicValidationError, match="idempotency_key"):
        await run(handler, key=bad_key)
    handler.assert_not_called()


def test_key_is_scoped_to_one_operation():
    calls = []

    def handler(req):
        calls.append(req.headers.get("Idempotency-Key"))
        return httpx.Response(200, json={"data": []})

    with Talonic(api_key="test-key", transport=httpx.MockTransport(handler)) as client:
        client.extract(**INVOICE, idempotency_key="job-a")
        client.schemas.list()
        client.extract(**INVOICE)
        client.extract(**INVOICE, idempotency_key="job-b")
    assert calls == ["job-a", None, None, "job-b"]

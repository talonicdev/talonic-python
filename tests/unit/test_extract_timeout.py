"""extract() timing: its own, longer timeout, and no second upload after a read timeout."""

import httpx
import pytest
import respx

from talonic import (
    AsyncTalonic,
    Talonic,
    TalonicNetworkError,
    TalonicServerError,
    TalonicTimeoutError,
)
from talonic._config import TalonicConfig
from talonic._http import BaseTransport

EXTRACT_URL = "https://api.talonic.com/v1/extract"
SCHEMAS_URL = "https://api.talonic.com/v1/schemas"
SCHEMA = {"type": "object", "properties": {"vendor_name": {"type": "string"}}}


def _ok() -> httpx.Response:
    return httpx.Response(200, json={"status": "complete", "data": {"vendor_name": "Acme"}})


def _empty_list() -> httpx.Response:
    return httpx.Response(200, json={"data": []})


def _read_timeout(route: respx.Route) -> float:
    return route.calls.last.request.extensions["timeout"]["read"]


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    """Retries wait a random backoff; these tests only count attempts."""
    monkeypatch.setattr(BaseTransport, "_backoff_delay", lambda self, attempt: 0.0)


def test_config_extract_timeout_defaults_to_five_minutes():
    assert TalonicConfig(api_key="tlnc_x").extract_timeout == 300.0


@respx.mock
def test_extract_waits_longer_than_other_calls():
    extract = respx.post(EXTRACT_URL).mock(return_value=_ok())
    schemas = respx.get(SCHEMAS_URL).mock(return_value=_empty_list())
    with Talonic(api_key="tlnc_x") as c:
        c.extract(document_id="doc_1", schema=SCHEMA)
        c.schemas.list()
    assert _read_timeout(extract) == 300.0
    assert _read_timeout(schemas) == 60.0


@respx.mock
def test_extract_timeout_is_configurable():
    extract = respx.post(EXTRACT_URL).mock(return_value=_ok())
    with Talonic(api_key="tlnc_x", extract_timeout=12.5) as c:
        c.extract(document_id="doc_1", schema=SCHEMA)
    assert _read_timeout(extract) == 12.5


@respx.mock
def test_timeout_does_not_change_the_extract_timeout():
    extract = respx.post(EXTRACT_URL).mock(return_value=_ok())
    schemas = respx.get(SCHEMAS_URL).mock(return_value=_empty_list())
    with Talonic(api_key="tlnc_x", timeout=5.0) as c:
        c.extract(document_id="doc_1", schema=SCHEMA)
        c.schemas.list()
    assert _read_timeout(extract) == 300.0
    assert _read_timeout(schemas) == 5.0


@respx.mock
def test_extract_is_not_sent_again_after_a_read_timeout():
    extract = respx.post(EXTRACT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with Talonic(api_key="tlnc_x", max_retries=3) as c, pytest.raises(TalonicTimeoutError):
        c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1


@respx.mock
def test_extract_is_retried_when_the_connection_was_never_made():
    extract = respx.post(EXTRACT_URL).mock(side_effect=[httpx.ConnectTimeout("no route"), _ok()])
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        r = c.extract(document_id="doc_1", schema=SCHEMA)
    assert r.data["status"] == "complete"
    assert extract.call_count == 2


@respx.mock
def test_keyed_extract_can_retry_a_server_error():
    extract = respx.post(EXTRACT_URL).mock(side_effect=[httpx.Response(503), _ok()])
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        r = c.extract(document_id="doc_1", schema=SCHEMA, idempotency_key="job-1")
    assert r.data["status"] == "complete"
    assert extract.call_count == 2


@respx.mock
def test_other_calls_are_still_retried_after_a_read_timeout():
    schemas = respx.get(SCHEMAS_URL).mock(side_effect=[httpx.ReadTimeout("slow"), _empty_list()])
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        c.schemas.list()
    assert schemas.call_count == 2


@respx.mock
async def test_async_extract_waits_longer_than_other_calls():
    extract = respx.post(EXTRACT_URL).mock(return_value=_ok())
    schemas = respx.get(SCHEMAS_URL).mock(return_value=_empty_list())
    async with AsyncTalonic(api_key="tlnc_x", extract_timeout=45.0) as c:
        await c.extract(document_id="doc_1", schema=SCHEMA)
        await c.schemas.list()
    assert _read_timeout(extract) == 45.0
    assert _read_timeout(schemas) == 60.0


@respx.mock
async def test_async_extract_is_not_sent_again_after_a_read_timeout():
    extract = respx.post(EXTRACT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    async with AsyncTalonic(api_key="tlnc_x", max_retries=3) as c:
        with pytest.raises(TalonicTimeoutError):
            await c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1


@respx.mock
async def test_async_extract_is_retried_when_the_connection_was_never_made():
    extract = respx.post(EXTRACT_URL).mock(side_effect=[httpx.ConnectTimeout("no route"), _ok()])
    async with AsyncTalonic(api_key="tlnc_x", max_retries=3) as c:
        r = await c.extract(document_id="doc_1", schema=SCHEMA)
    assert r.data["status"] == "complete"
    assert extract.call_count == 2


# --- extract() is sent again only when the API clearly did not start working on it ---


@pytest.mark.parametrize("status", [500, 502, 503, 504])
@respx.mock
def test_extract_is_not_sent_again_after_an_ambiguous_server_error(status):
    """A gateway can answer 5xx after the upload arrived and is being processed."""
    extract = respx.post(EXTRACT_URL).mock(return_value=httpx.Response(status))
    with Talonic(api_key="tlnc_x", max_retries=3) as c, pytest.raises(TalonicServerError):
        c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1


@respx.mock
def test_extract_is_retried_when_rate_limited():
    extract = respx.post(EXTRACT_URL).mock(side_effect=[httpx.Response(429), _ok()])
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        r = c.extract(document_id="doc_1", schema=SCHEMA)
    assert r.data["status"] == "complete"
    assert extract.call_count == 2


@respx.mock
def test_extract_is_not_sent_again_when_the_connection_breaks_mid_request():
    extract = respx.post(EXTRACT_URL).mock(side_effect=httpx.ReadError("connection reset"))
    with Talonic(api_key="tlnc_x", max_retries=3) as c, pytest.raises(TalonicNetworkError):
        c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1


@respx.mock
def test_extract_is_retried_when_the_connection_is_refused():
    extract = respx.post(EXTRACT_URL).mock(side_effect=[httpx.ConnectError("refused"), _ok()])
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        r = c.extract(document_id="doc_1", schema=SCHEMA)
    assert r.data["status"] == "complete"
    assert extract.call_count == 2


@respx.mock
def test_other_calls_are_still_retried_on_a_500_and_a_broken_connection():
    schemas = respx.get(SCHEMAS_URL).mock(
        side_effect=[httpx.Response(500), httpx.ReadError("connection reset"), _empty_list()]
    )
    with Talonic(api_key="tlnc_x", max_retries=3) as c:
        c.schemas.list()
    assert schemas.call_count == 3


@respx.mock
async def test_async_extract_is_not_sent_again_after_a_bad_gateway():
    extract = respx.post(EXTRACT_URL).mock(return_value=httpx.Response(502))
    async with AsyncTalonic(api_key="tlnc_x", max_retries=3) as c:
        with pytest.raises(TalonicServerError):
            await c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1


@respx.mock
async def test_async_extract_is_not_sent_again_when_the_connection_breaks_mid_request():
    extract = respx.post(EXTRACT_URL).mock(side_effect=httpx.ReadError("connection reset"))
    async with AsyncTalonic(api_key="tlnc_x", max_retries=3) as c:
        with pytest.raises(TalonicNetworkError):
            await c.extract(document_id="doc_1", schema=SCHEMA)
    assert extract.call_count == 1

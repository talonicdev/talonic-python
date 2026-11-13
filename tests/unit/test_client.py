"""Talonic + AsyncTalonic — wiring, top-level extract, top-level search."""

import json

import httpx
import pytest
import respx

from talonic import AsyncTalonic, Talonic
from talonic._types.extract_input import ExtractInputError
from talonic.client import _guess_content_type
from tests.unit._multipart import parse_multipart

EXTRACT_URL = "https://api.talonic.com/v1/extract"
SCHEMA = {"type": "object", "properties": {"vendor_name": {"type": "string"}}}


def _ok() -> httpx.Response:
    return httpx.Response(200, json={"data": {"vendor_name": "Acme"}, "confidence": {"overall": 1}})


def test_construct_with_explicit_key():
    c = Talonic(api_key="tlnc_x")
    for resource in ("documents", "extractions", "fields", "jobs", "schemas", "credits"):
        assert getattr(c, resource) is not None
    assert c.pricing is not None
    assert c.usage is not None


@respx.mock
def test_extract_file_path_sends_file_and_stringified_schema(tmp_path):
    f = tmp_path / "invoice.pdf"
    f.write_bytes(b"%PDF-1.4\n%%EOF\n")
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    r = Talonic(api_key="tlnc_x").extract(file_path=f, schema=SCHEMA)
    assert r.data["data"]["vendor_name"] == "Acme"

    parts = parse_multipart(route.calls.last.request)
    assert parts["file"].filename == "invoice.pdf"
    assert parts["file"].content_type == "application/pdf"
    assert parts["file"].content == b"%PDF-1.4\n%%EOF\n"
    # The API validates `schema` as a string: it must be JSON text, with `required` filled in.
    assert json.loads(parts["schema"].text) == {**SCHEMA, "required": ["vendor_name"]}
    assert parts["schema"].filename is None
    assert set(parts) == {"file", "schema"}


@respx.mock
def test_extract_file_data_uses_filename_and_content_type_override():
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(
        file_data=b"scan", filename="scan.bin", content_type="image/png", schema_id="sch_1"
    )
    parts = parse_multipart(route.calls.last.request)
    assert parts["file"].filename == "scan.bin"
    assert parts["file"].content_type == "image/png"
    assert parts["schema_id"].text == "sch_1"


@respx.mock
def test_extract_file_url_is_multipart_not_json():
    """The endpoint only accepts form fields; a JSON body with an object schema is a 400."""
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(file_url="https://example.com/i.pdf", schema=SCHEMA)
    parts = parse_multipart(route.calls.last.request)
    assert parts["file_url"].text == "https://example.com/i.pdf"
    assert parts["file_url"].filename is None
    assert json.loads(parts["schema"].text)["properties"] == SCHEMA["properties"]
    assert "file" not in parts


@respx.mock
def test_extract_document_id():
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(document_id="doc_1", schema_id="sch_1")
    parts = parse_multipart(route.calls.last.request)
    assert {k: v.text for k, v in parts.items()} == {"document_id": "doc_1", "schema_id": "sch_1"}


@respx.mock
def test_extract_flags_are_lowercase_string_literals():
    """The API accepts only the strings "true"/"false" — never Python's "True"."""
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(
        document_id="doc_1",
        schema_id="sch_1",
        include_markdown=True,
        include_provenance=True,
        instructions="Amounts in EUR.",
        options={"language_hint": "de", "strict": True},
    )
    parts = parse_multipart(route.calls.last.request)
    assert parts["include_markdown"].text == "true"
    assert parts["include_provenance"].text == "true"
    assert parts["instructions"].text == "Amounts in EUR."
    assert json.loads(parts["options"].text) == {"language_hint": "de", "strict": True}


@respx.mock
def test_extract_flags_omitted_by_default():
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(document_id="doc_1", schema_id="sch_1")
    parts = parse_multipart(route.calls.last.request)
    assert "include_markdown" not in parts
    assert "include_provenance" not in parts
    assert "options" not in parts


@respx.mock
def test_extract_schema_as_json_string_is_passed_through():
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    Talonic(api_key="tlnc_x").extract(document_id="doc_1", schema='{"type":"object"}')
    assert parse_multipart(route.calls.last.request)["schema"].text == '{"type":"object"}'


def test_extract_requires_schema_or_schema_id():
    with pytest.raises(ExtractInputError, match="schema"):
        Talonic(api_key="tlnc_x").extract(file_url="https://example.com/i.pdf")


def test_extract_rejects_schema_and_schema_id_together():
    with pytest.raises(ExtractInputError, match="not both"):
        Talonic(api_key="tlnc_x").extract(document_id="d", schema=SCHEMA, schema_id="sch_1")


def test_extract_auto_populates_required():
    """If properties is supplied but required is missing, fill it from keys."""
    from talonic.client import _normalize_schema  # private helper exercised

    out = _normalize_schema(
        {"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "number"}}}
    )
    assert out["required"] == ["a", "b"]


def test_extract_keeps_explicit_required():
    from talonic.client import _normalize_schema

    schema = {"type": "object", "properties": {"a": {}, "b": {}}, "required": ["a"]}
    assert _normalize_schema(schema)["required"] == ["a"]


def test_extract_two_file_sources_raises():
    with pytest.raises(ExtractInputError, match="exactly one"):
        Talonic(api_key="tlnc_x").extract(
            file_path="/tmp/x",
            file_url="https://x",
            schema={"type": "object", "properties": {"x": {"type": "string"}}},
        )


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("a.pdf", "application/pdf"),
        ("A.PDF", "application/pdf"),
        ("scan.jpeg", "image/jpeg"),
        ("notes.md", "text/markdown"),
        ("mail.msg", "application/vnd.ms-outlook"),
        ("mail.eml", "message/rfc822"),
        ("photo.webp", "image/webp"),
        (
            "contract.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("archive.tar.zip", "application/zip"),
        ("noextension", "application/octet-stream"),
        ("trailingdot.", "application/octet-stream"),
        ("weird.xyz", "application/octet-stream"),
    ],
)
def test_content_type_is_deterministic(filename, expected):
    assert _guess_content_type(filename) == expected


@respx.mock
def test_search_sends_q():
    """The API reads `q`; any other name returns an empty result set without an error."""
    route = respx.get("https://api.talonic.com/v1/search").mock(
        return_value=httpx.Response(
            200,
            json={"documents": [], "fieldMatches": [], "sources": [], "schemas": [], "fields": []},
        )
    )
    Talonic(api_key="tlnc_x").search("invoices", limit=5)
    assert dict(route.calls.last.request.url.params) == {"q": "invoices", "limit": "5"}


@respx.mock
async def test_extract_async(tmp_path):
    f = tmp_path / "i.pdf"
    f.write_bytes(b"%PDF-1.4\n%%EOF\n")
    route = respx.post(EXTRACT_URL).mock(return_value=_ok())
    async with AsyncTalonic(api_key="tlnc_x") as c:
        r = await c.extract(file_path=str(f), schema=SCHEMA, include_markdown=True)
    assert r.data["data"]["vendor_name"] == "Acme"
    parts = parse_multipart(route.calls.last.request)
    assert parts["file"].content_type == "application/pdf"
    assert parts["include_markdown"].text == "true"


@respx.mock
async def test_search_async():
    route = respx.get("https://api.talonic.com/v1/search").mock(
        return_value=httpx.Response(200, json={"documents": []})
    )
    async with AsyncTalonic(api_key="tlnc_x") as c:
        await c.search("x")
    assert dict(route.calls.last.request.url.params) == {"q": "x"}

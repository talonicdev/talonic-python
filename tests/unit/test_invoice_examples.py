"""Exercise the examples without credentials, network requests or real files."""

import json

import httpx
import pytest

from examples import async_batch, extract_invoice, read_saved_invoice, review_invoice
from talonic import AsyncTalonic, Talonic
from tests.unit._multipart import parse_multipart


def test_offline_saved_invoice_example(monkeypatch, capsys):
    seen = []
    original = read_saved_invoice.fixture

    def inspect(request):
        seen.append((request.method, dict(request.url.params)))
        return original(request)

    monkeypatch.setattr(read_saved_invoice, "fixture", inspect)
    read_saved_invoice.main()
    assert seen == [
        ("GET", {"request_id": read_saved_invoice.REQUEST, "include_provenance": "true"}),
        ("GET", {}),
    ]
    assert capsys.readouterr().out.splitlines() == [
        "Saved result GBP 85",
        "Current capture GBP 95",
        "Review page 1 against 'B   GBP 95.00'",
    ]


def test_offline_request_and_citation(monkeypatch, capsys):
    original = review_invoice.mock_extract

    def inspect(request):
        parts = parse_multipart(request)
        assert set(parts) == {"document_id", "schema", "include_provenance"}
        assert parts["document_id"].text == review_invoice.DOCUMENT_ID
        assert json.loads(parts["schema"].text) == review_invoice.SCHEMA
        assert parts["include_provenance"].text == "true"
        return original(request)

    monkeypatch.setattr(review_invoice, "mock_extract", inspect)
    review_invoice.main()
    assert "B · 85 GBP · check page 1" in capsys.readouterr().out


@pytest.mark.parametrize("citation", [None, {"page": None, "source_text": "85"}, [None]])
def test_missing_or_repeated_amount_needs_review(citation):
    result = review_invoice.review(
        {
            "status": "complete",
            "data": {"line_id": "B", "invoice_net": 85, "currency": "GBP"},
            "provenance": {"invoice_net": citation},
        }
    )
    assert "No usable amount citation" in result


@pytest.mark.parametrize(
    "status,expected", [("processing", 2), ("failed", 1), ("complete", 0), ("no_page", 2)]
)
async def test_live_examples_check_status_before_data(
    status, expected, tmp_path, monkeypatch, capsys
):
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(b"fixture")
    payload = {"status": status, "document": {"id": review_invoice.DOCUMENT_ID}}
    if status in ("complete", "no_page"):
        payload.update(
            status="complete",
            data={"vendor_name": "A", "total_amount": 85},
            provenance={
                "total_amount": {"page": None if status == "no_page" else 1, "source_text": "85"}
            },
        )

    def reply(request):
        return httpx.Response(202 if status == "processing" else 200, json=payload)

    options = dict(api_key="mock", base_url="https://example.invalid")
    monkeypatch.setattr(
        extract_invoice, "Talonic", lambda: Talonic(**options, transport=httpx.MockTransport(reply))
    )
    monkeypatch.setattr(
        async_batch,
        "AsyncTalonic",
        lambda: AsyncTalonic(**options, transport=httpx.MockTransport(reply)),
    )
    assert extract_invoice.main(str(path)) == expected
    assert await async_batch.main([str(path)]) == (0 if status == "no_page" else expected)
    if status == "processing":
        assert capsys.readouterr().out.count(review_invoice.DOCUMENT_ID) == 2
        assert review_invoice.DOCUMENT_ID in review_invoice.review(payload)

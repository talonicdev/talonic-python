"""Review one fictional invoice line with the real SDK and a local HTTP mock.

Run with python examples/review_invoice.py. No API key, upload or account is used.
The response is scripted. It cannot measure document extraction accuracy.
"""

from typing import Any

import httpx

from talonic import Talonic

DOCUMENT_ID = "00000000-0000-4000-8000-000000000002"
SCHEMA = {
    "type": "object",
    "properties": {
        "line_id": {"type": "string"},
        "invoice_net": {"type": "number"},
        "currency": {"type": "string"},
    },
    "required": ["line_id", "invoice_net", "currency"],
}


def mock_extract(request: httpx.Request) -> httpx.Response:
    if request.method != "POST" or request.url.path != "/v1/extract":
        raise ValueError("Unexpected mock request")
    return httpx.Response(
        200,
        json={
            "status": "complete",
            "document": {"id": DOCUMENT_ID, "filename": "line-b.pdf"},
            "extraction_id": DOCUMENT_ID,
            "data": {"line_id": "B", "invoice_net": 85, "currency": "GBP"},
            "provenance": {"invoice_net": {"page": 1, "source_text": "B   GBP 85.00"}},
        },
    )


def review(response: dict[str, Any]) -> str:
    """Check the amount citation for this single-line schema before using the value."""
    if response.get("status") == "processing":
        return f"Pending. Check document {response['document']['id']} without uploading again."
    if response.get("status") != "complete":
        return "Stop. No completed extraction."
    line = response.get("data") or {}
    if line.get("line_id") != "B" or line.get("currency") != "GBP":
        return "Review the line identifier and currency."
    amount = line.get("invoice_net")
    if type(amount) not in (int, float):
        return "Review the net amount."
    evidence = (response.get("provenance") or {}).get("invoice_net")
    if (
        not isinstance(evidence, dict)
        or not evidence.get("page")
        or not evidence.get("source_text")
    ):
        return "Review the original invoice. No usable amount citation."
    return f"B · {amount} GBP · check page {evidence['page']} against {evidence['source_text']!r}"


def main() -> None:
    with Talonic(
        api_key="offline-placeholder",
        base_url="https://example.invalid",
        transport=httpx.MockTransport(mock_extract),
        max_retries=0,
    ) as client:
        result = client.extract(
            document_id=DOCUMENT_ID,
            schema=SCHEMA,
            include_provenance=True,
        )
        print(review(result.data))


if __name__ == "__main__":
    main()

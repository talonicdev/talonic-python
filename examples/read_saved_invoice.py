"""Verify an earlier invoice result after the current capture changed.

Run python examples/read_saved_invoice.py. This uses the SDK against a local
HTTP mock. Both responses are fictional. There is no upload or live API call.
"""

import httpx

from talonic import Talonic

DOCUMENT = "00000000-0000-4000-8000-000000000003"
REQUEST = "req_paper_cartons"


def fixture(request: httpx.Request) -> httpx.Response:
    if request.method != "GET" or request.url.path != f"/v1/extractions/{DOCUMENT}":
        raise ValueError("Expected an extraction read")
    params = request.url.params
    run = params.get("request_id")
    if run is not None and run != REQUEST:
        return httpx.Response(404, json={"message": "No stored result"})
    # A reviewer corrected a misread amount. The saved schema result keeps
    # the original mistake. Its citation points to the amount on the page.
    saved = run is not None
    body = {
        "id": DOCUMENT,
        "status": "complete",
        "document": {"id": DOCUMENT, "filename": "cartons.pdf"},
        "data": {"line_id": "B", "invoice_net": 85 if saved else 95, "currency": "GBP"},
    }
    if saved:
        body["request_id"] = REQUEST
    if params.get("include_provenance") == "true":
        body["provenance"] = {"invoice_net": {"page": 1, "source_text": "B   GBP 95.00"}}
    return httpx.Response(200, json=body)


def main() -> None:
    with Talonic(
        api_key="offline-placeholder",
        base_url="https://example.invalid",
        transport=httpx.MockTransport(fixture),
        max_retries=0,
    ) as client:
        original = client.extractions.get(
            DOCUMENT, request_id=REQUEST, include_provenance=True
        ).data
        current = client.extractions.get(DOCUMENT).data

    for result in (original, current):
        if result.get("status") != "complete" or result.get("id") != DOCUMENT:
            raise ValueError("Check the document and its status")
        if result["data"].get("currency") != "GBP" or result["data"].get("line_id") != "B":
            raise ValueError("Check the line and currency")
    source = (original.get("provenance") or {}).get("invoice_net")
    if not isinstance(source, dict) or not source.get("page") or not source.get("source_text"):
        raise ValueError("Check the original page. Missing citation.")
    print(f"Saved result GBP {original['data']['invoice_net']}")
    print(f"Current capture GBP {current['data']['invoice_net']}")
    print(f"Review page {source['page']} against {source['source_text']!r}")


if __name__ == "__main__":
    main()

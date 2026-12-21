"""Extract structured data from one document.

Usage:
    export TALONIC_API_KEY=tlnc_...
    python examples/extract_invoice.py examples/sample-invoice.pdf
"""

from __future__ import annotations

import sys

from talonic import Talonic, TalonicError

SCHEMA = {
    "type": "object",
    "properties": {
        "vendor_name": {"type": "string"},
        "invoice_number": {"type": "string"},
        "total_amount": {"type": "number"},
        "due_date": {"type": "string", "format": "date"},
    },
    "required": ["vendor_name", "total_amount"],
}


def main(path: str) -> int:
    with Talonic() as client:  # reads TALONIC_API_KEY
        try:
            result = client.extract(file_path=path, schema=SCHEMA, include_provenance=True)
        except TalonicError as exc:
            print(f"{exc.code or type(exc).__name__}: {exc.message}", file=sys.stderr)
            return 1

    response = result.data
    if response.get("status") == "processing":
        print("Pending. Check the existing document:", response["document"]["id"])
        return 2
    if response.get("status") != "complete" or not isinstance(response.get("data"), dict):
        print("No completed extraction.", file=sys.stderr)
        return 1
    if type(response["data"].get("total_amount")) not in (int, float):
        print("Review the original invoice. No numeric total.")
        return 2
    print("document:  ", response["document"]["id"])
    print("values:    ", response["data"])
    print("confidence:", (response.get("confidence") or {}).get("overall"))
    evidence = (response.get("provenance") or {}).get("total_amount")
    if (
        not isinstance(evidence, dict)
        or not evidence.get("page")
        or not evidence.get("source_text")
    ):
        print("Review the original invoice. No usable total citation.")
        return 2
    print("check total against:", evidence["source_text"], "on page", evidence["page"])
    if result.cost is not None:
        print("cost:      ", result.cost.cost_credits, "credits")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "examples/sample-invoice.pdf"))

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
            result = client.extract(file_path=path, schema=SCHEMA)
        except TalonicError as exc:
            print(f"{exc.code or type(exc).__name__}: {exc.message}", file=sys.stderr)
            return 1

    response = result.data
    print("document:  ", response["document"]["id"])
    print("values:    ", response["data"])
    print("confidence:", response["confidence"]["overall"])
    if result.cost is not None:
        print("cost:      ", result.cost.cost_credits, "credits")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "examples/sample-invoice.pdf"))

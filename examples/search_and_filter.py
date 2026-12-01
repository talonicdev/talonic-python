"""Read-only tour of a workspace: search, page through documents, filter by a value.

Nothing here uploads, extracts or changes anything, so it costs no credits.

Usage:
    export TALONIC_API_KEY=tlnc_...
    python examples/search_and_filter.py "invoice"
"""

from __future__ import annotations

import sys

from talonic import Talonic


def main(query: str) -> int:
    with Talonic() as client:  # reads TALONIC_API_KEY
        # 1. Search across documents, field values, schemas and fields.
        hits = client.search(query, limit=5).data
        print(f"search {query!r}: {len(hits['documents'])} documents")

        # 2. Page through documents, newest first, with a cursor.
        page = client.documents.list(limit=3, status="completed").data
        for doc in page["data"]:
            print("document:", doc["id"], doc.get("filename"))
        cursor = page.get("pagination", {}).get("next_cursor")
        if cursor:
            older = client.documents.list(limit=3, status="completed", cursor=cursor).data
            print(f"next page: {len(older['data'])} more")

        # 3. Filter by an extracted value. Search also returns the fields that match the
        #    query; the ones marked `filterable` hold extracted data and can be filtered on.
        filterable = [f for f in hits["fields"] if f.get("filterable")]
        if filterable:
            field = filterable[0]
            matches = client.documents.filter(
                conditions=[{"fieldId": field["id"], "operator": "is_not_empty"}],
                page=1,
                limit=3,
            ).data
            print(f"documents with a value for {field['displayName']!r}: {matches['total']}")
        else:
            print("no filterable field matches this query yet")

        # 4. Credits left in the workspace.
        print("credits:", client.credits.get_balance().data["balance_credits"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "invoice"))

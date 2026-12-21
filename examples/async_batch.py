"""Extract several documents concurrently with the async client.

Usage:
    export TALONIC_API_KEY=tlnc_...
    python examples/async_batch.py invoice-1.pdf invoice-2.pdf invoice-3.pdf
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from talonic import AsyncTalonic, TalonicError

SCHEMA = {
    "type": "object",
    "properties": {
        "vendor_name": {"type": "string"},
        "total_amount": {"type": "number"},
    },
    "required": ["vendor_name", "total_amount"],
}

MAX_PARALLEL = 4


async def extract_one(
    client: AsyncTalonic, gate: asyncio.Semaphore, path: str
) -> tuple[str, dict[str, Any] | None, str | None]:
    async with gate:
        try:
            result = await client.extract(file_path=path, schema=SCHEMA)
        except TalonicError as exc:
            return path, None, f"{exc.code or type(exc).__name__}: {exc.message}"
    return path, result.data, None


async def main(paths: list[str]) -> int:
    gate = asyncio.Semaphore(MAX_PARALLEL)
    async with AsyncTalonic() as client:  # reads TALONIC_API_KEY
        outcomes = await asyncio.gather(*(extract_one(client, gate, p) for p in paths))

    failed = 0
    pending = 0
    for path, response, error in outcomes:
        if response is None:
            failed += 1
            print(f"{path}: failed ({error})")
        elif response.get("status") == "processing":
            pending += 1
            print(f"{path}: pending [document {response['document']['id']}]")
        elif response.get("status") != "complete" or not isinstance(response.get("data"), dict):
            failed += 1
            print(f"{path}: no completed extraction")
        else:
            print(f"{path}: {response['data']}  [document {response['document']['id']}]")
    return 1 if failed else 2 if pending else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:] or ["examples/sample-invoice.pdf"])))

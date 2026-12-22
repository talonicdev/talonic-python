"""Verify one public, fictional work order. This command never creates an SDK client."""

from __future__ import annotations

import json
from time import monotonic

import httpx

_SOURCE = "https://mcp.talonic.com/sample"
_ORDER = "WO-50480"
# The public fixture at https://talonic.com/registry-sample.json, independent of the reply.
_SNAPSHOT = "0aecfeca15f27061786acace56c8d9a9e942760fd6a6ac7b76ad6e84a5e3bef7"
_LIMIT = 32_768


class SampleError(Exception):
    """A fixed diagnostic that never includes an arbitrary response body."""


def _fetch() -> tuple[str, str]:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "talonic_sample_trace", "arguments": {"value": _ORDER}},
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "Accept-Encoding": "identity",
        "User-Agent": "talonic-python-sample/1",
    }
    # No workspace settings, environment proxies, redirect hops, retries or local parameters.
    try:
        until = monotonic() + 15
        with (
            httpx.Client(trust_env=False, follow_redirects=False, timeout=10.0) as client,
            client.stream("POST", _SOURCE, json=body, headers=headers) as response,
        ):
            if response.status_code == 429:
                raise SampleError("The public sample is busy. Wait before trying again.")
            if response.status_code != 200:
                raise SampleError("The public sample is unavailable. Try again later.")
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise SampleError("The public sample returned an unexpected encoding.")
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > _LIMIT or monotonic() > until:
                    raise SampleError("The public sample exceeded the response limit.")
                raw.extend(chunk)
            return raw.decode("utf-8"), content_type
    except httpx.HTTPError:
        raise SampleError("Could not reach the public sample. Check your connection.") from None


def _verify(raw: str, content_type: str) -> dict[str, object]:
    if content_type == "text/event-stream":
        lines = [line[5:].strip() for line in raw.splitlines() if line.startswith("data:")]
        if len(lines) != 1:
            raise ValueError
        raw = lines[0]
    elif content_type != "application/json":
        raise ValueError
    reply = json.loads(raw)
    if (
        reply["jsonrpc"] != "2.0"
        or type(reply["id"]) is not int
        or reply["id"] != 1
        or "error" in reply
        or reply["result"].get("isError", False) is not False
    ):
        raise ValueError
    result = reply["result"]["structuredContent"]
    if (
        result["synthetic"] is not True
        or result["snapshot"] != _SNAPSHOT
        or result["next"] is not None
        or type(result["direct"]) is not int
        or result["direct"] != 1
        or type(result["total"]) is not int
        or result["total"] != 3
        or not isinstance(result["evidence"], list)
    ):
        raise ValueError
    job, issue, home = result["evidence"]
    paths = ["Maintenance/jobs", "Maintenance/issues", "Property/properties"]
    records = [row["record"] for row in result["evidence"]]
    if (
        [row["path"] for row in result["evidence"]] != paths
        or not all(type(number) is int for number in records)
        or records != [1, 1, 448]
        or job["via"] is not None
        or issue["via"] != {"path": paths[0], "record": 1, "ref": "IssueId", "key": "IssueId"}
        or home["via"]
        != {"path": paths[1], "record": 1, "ref": "PropertyRef", "key": "Property ID"}
        or type(issue["via"]["record"]) is not int
        or type(home["via"]["record"]) is not int
        or job["cells"]["JobRef"] != _ORDER
        or job["cells"]["IssueId"] != issue["cells"]["IssueId"]
        or issue["cells"]["IssueId"] != "FX-101839"
        or issue["cells"]["PropertyRef"] != home["cells"]["Property ID"]
        or home["cells"]["Property ID"] != "PRP-21346"
    ):
        raise ValueError
    return {
        "synthetic": True,
        "source": _SOURCE,
        "work_order": job["cells"]["JobRef"],
        "issue": issue["cells"]["IssueId"],
        "property": home["cells"]["Property ID"],
        "evidence": [
            {"path": row["path"], "record": row["record"], "via": row["via"]}
            for row in (job, issue, home)
        ],
        "check": "https://talonic.com/registry-sample.json",
        "guide": "https://talonic.com/docs/data-registry/discover-tables-and-permissions",
    }


def work_order() -> dict[str, object]:
    """Accept only a complete three-record answer for the published sample."""
    try:
        return _verify(*_fetch())
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise SampleError("The answer did not match the three public records.") from None

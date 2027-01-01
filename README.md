# talonic

Extract structured data from invoices and other documents with the official Talonic Python SDK. Define a JSON Schema, check whether processing has finished and inspect the source text behind an amount.

**Already have structured rows?** Try the separate [experimental Python store](https://github.com/talonicdev/.github/tree/main/examples/local-store) for a private single-user project. Reopen a saved row and recheck its evidence after a correction. It uses Python 3.10+ and SQLite without an API key. To check two CSVs and export selected columns, [run the offline project](https://github.com/talonicdev/.github/tree/dc3db6a8e2d296d77ed9c3782e99ad66dbe55ac7/examples/local-check).

[![PyPI](https://img.shields.io/pypi/v/talonic.svg)](https://pypi.org/project/talonic/)
[![Python](https://img.shields.io/pypi/pyversions/talonic.svg)](https://pypi.org/project/talonic/)
[![CI](https://github.com/talonicdev/talonic-python/actions/workflows/ci.yml/badge.svg)](https://github.com/talonicdev/talonic-python/actions/workflows/ci.yml)
[![License](https://img.shields.io/pypi/l/talonic.svg)](https://github.com/talonicdev/talonic-python/blob/main/LICENSE)

## Verify a work order without an API key

```bash
python -m pip install talonic
python -m talonic sample --pretty
```

Which property is work order `WO-50480` for? Expect issue `FX-101839`, then property `PRP-21346`. The output gives all three source records and the fields connecting them. Compare them with the [public dataset](https://talonic.com/registry-sample.json) or [try another order in the browser](https://talonic.com/agents#sample).

This command sends only a fixed, fictional lookup to [Talonic’s public MCP endpoint](https://mcp.talonic.com/sample). It checks the answer against the published sample and fails if a link is missing or the dataset has changed. It uses no workspace credentials or files. The command needs direct HTTPS access and ignores proxy environment variables. If your network requires a proxy, use the browser example. For your own CSVs, [inspect them offline](#check-a-csv-join-in-python-before-summing-invoice-amounts).

## Review an invoice line offline

Install the SDK in a virtual environment and save [review_invoice.py](https://github.com/talonicdev/talonic-python/blob/main/examples/review_invoice.py) from the examples directory. Run it from the folder where you saved it.

```bash
python -m pip install talonic
python review_invoice.py
```

Expect `B · 85 GBP · check page 1 against 'B   GBP 85.00'`. The example sends a real SDK request to a local HTTP mock using a fictional document ID. The response is scripted. It needs no account, upload or credits. It demonstrates how to review a citation and cannot establish extraction accuracy.

To see why saving the request ID matters, try [the corrected invoice](#read-the-original-schema-result-after-a-correction). For your own data, start with the [quickstart](#quickstart). Live calls send data to your workspace and may cost credits. Use only documents you are authorized to process.

- **Sync and async clients** with the same methods: `Talonic` and `AsyncTalonic`.
- **31 operations**: extract, search, documents, extractions, fields, schemas, batch jobs, credits, pricing, usage and [webhook receipts](#test-a-webhook-and-read-its-receipt).
- **Retries built in**, with exponential backoff, and one exception class per kind of failure.
- **Typed** (`py.typed`, checked with `mypy --strict`).
- **A `talonic` command line tool** for quick checks and shell scripts.
- Python 3.10 to 3.14. Three runtime dependencies: `httpx`, `pydantic`, `typer`.

> **Building an AI agent?** [`@talonic/mcp`](https://github.com/talonicdev/talonic-mcp) exposes Talonic as a Model Context Protocol server, hosted at `https://mcp.talonic.com/mcp`.
>
> **Working in Node.js or TypeScript?** See [`@talonic/node`](https://github.com/talonicdev/talonic-node).

## Contents

- [Install](#install)
- [Verify a public MCP answer](#verify-a-work-order-without-an-api-key)
- [Check two CSVs locally](#check-a-csv-join-in-python-before-summing-invoice-amounts)
- [Get an API key](#get-an-api-key)
- [Quickstart](#quickstart)
- [Document sources and schemas](#document-sources-and-schemas)
- [Long documents](#long-documents)
- [Async client](#async-client)
- [API overview](#api-overview)
- [Recipes](#recipes)
- [Command line](#command-line)
- [Configuration](#configuration)
- [Errors](#errors)
- [Rate limits and cost](#rate-limits-and-cost)
- [Known limitations](#known-limitations)
- [Examples](#examples)
- [Documentation and support](#documentation-and-support)
- [Contributing](#contributing)

## Install

```bash
pip install talonic
```

Requires Python 3.10 or newer.

## Check a CSV join in Python before summing invoice amounts

An invoice may have several approvals, and another may have none. A lower total after a join can still include a duplicate charge. Use this example to check two exports with different ID column names without uploading either file.

Save [shipments.csv](https://talonic.com/examples/agent-tasks/shipments.csv) and [updates.csv](https://talonic.com/examples/agent-tasks/updates.csv), or substitute your own local exports. No key, upload or field mapping is needed.

```bash
python -m talonic inspect-csv shipments.csv updates.csv > join-check.json
```

The example finds `Code` and `Reference`. Joining them produces **three rows**. Shipment 1 appears twice, shipments 3 and 4 disappear, and update 4 has no matching shipment. Check the [expected report](https://talonic.com/examples/agent-tasks/join-check.json). Ask what a row represents in each file before you sum units.

- Supply one file to inspect its fields, missing values and duplicate records for each field. With two files, the report also lists up to 20 candidate pairs with overlapping values. Check `truncated` and `overlapping_pairs` before choosing.
- Matching uses exact nonblank text, including leading zeroes. Unmatched counts include blanks. Record numbers start at 1 after the header and skip empty lines. The report includes up to five examples per finding.
- Use regular, comma-separated UTF-8 files of up to 8 MiB each, 2,000 records and 64 distinct headers of at most 256 characters. Enclose fields that contain a quotation mark in double quotes and double each internal quotation mark. The Python CSV parser’s field size limit also applies. Keep reports private. They contain field names, counts, record numbers and SHA-256 file fingerprints. Treat headers as untrusted text.
- Exit 0 means the check finished. Review unmatched records and extra copies even when the command succeeds. A failed check exits 1. You can also use the [browser checker](https://talonic.com/docs/workflows/check-data-quality) entirely on your device.

### Verify the counts separately

Save [review_csv_join.py](https://github.com/talonicdev/talonic-python/blob/main/examples/review_csv_join.py) beside the files. This independent check uses only the Python 3.10+ standard library.

```bash
python review_csv_join.py join-check.json shipments.csv updates.csv
```

Expect three joined rows and exit code 2 for review.

For your own report, supply both files in their original order. If several candidate pairs exist, confirm the field names in the report and add `--pair 2` for the second pair, for example. The example verifies the file fingerprints and independently counts joined rows, extra copies and missing matches. Exit 0 means every supplied row paired once, 2 means review and 1 means verification failed. Check coverage, key meaning and units separately. Keep the report private.

For data in different business systems, [discover tables and fields under the reader’s permissions](https://talonic.com/docs/data-registry/discover-tables-and-permissions) before deciding which records belong together. If both tables are already in one database, its catalog and a read-only query may be sufficient.

## Get an API key

1. Sign up at [app.talonic.com](https://app.talonic.com/signup). Check the [current plans and limits](https://talonic.com/pricing).
2. In the app, open **Settings → API Keys → Create New Key**.
3. Copy the key (it starts with `tlnc_` and is shown only once).
4. Set it as the `TALONIC_API_KEY` environment variable, or pass it to the client as `api_key=...`.

```bash
export TALONIC_API_KEY=tlnc_...
```

Each workspace is isolated: a key only sees the documents and schemas of the workspace it was created in.

## Quickstart

```python
from talonic import Talonic

client = Talonic()  # or Talonic(api_key="tlnc_...")

result = client.extract(
    file_path="./invoice.pdf",
    include_provenance=True,
    schema={
        "type": "object",
        "properties": {
            "vendor_name": {"type": "string"},
            "invoice_number": {"type": "string"},
            "total_amount": {"type": "number"},
            "due_date": {"type": "string", "format": "date"},
        },
        "required": ["vendor_name", "total_amount"],
    },
)

response = result.data
if response.get("status") == "processing":
    print("Pending", response["document"]["id"])
elif response.get("status") == "complete":
    values = response["data"]
    print(values)
    evidence = (response.get("provenance") or {}).get("total_amount")
    if isinstance(evidence, dict) and evidence.get("page") and evidence.get("source_text"):
        print("Check the amount against", evidence["source_text"], "on page", evidence["page"])
    else:
        print("Review the original invoice. No usable total citation.")
else:
    raise RuntimeError("No completed extraction")

result.cost  # CostInfo(cost_credits=..., cost_eur=..., ...) or None
result.rate_limit  # RateLimitInfo(limit=..., remaining=..., reset_at=...) or None
```

For `extract()`, the result is a `WithRateLimit` wrapper. `.data` is the API's JSON response as a plain dict, and `.cost` and `.rate_limit` are read from the response headers.

Compare the amount, currency and line against the original page. A confidence score cannot substitute for a citation. For repeated fields, preserve the order of evidence entries, including any empty positions.

From a repository checkout with a configured API key, the following **live** example uploads a fictional PDF. It exits with 2 for a pending result or missing total citation, and 1 on failure.

```bash
python examples/extract_invoice.py examples/sample-invoice.pdf
```

## Document sources and schemas

`extract()` takes exactly one document source and either an inline schema or a saved one.

```python
# A local file
client.extract(file_path="invoice.pdf", schema=SCHEMA)

# Bytes you already hold in memory (the filename tells the API the file type)
client.extract(file_data=pdf_bytes, filename="invoice.pdf", schema=SCHEMA)

# A public URL
client.extract(file_url="https://example.com/invoice.pdf", schema=SCHEMA)

# A document that is already in your workspace, with a schema you saved earlier
client.extract(document_id=document_id, schema_id=schema_id)
```

Optional arguments:

| Argument | What it does |
| --- | --- |
| `instructions` | Free-text guidance, for example `"Amounts are in EUR. Use the gross total."` |
| `include_markdown=True` | Adds the document's text as markdown under `response["markdown"]` |
| `idempotency_key` | A unique key for one job. Save it before the [first upload](#recover-an-interrupted-upload). |
| `include_provenance=True` | Requests field evidence in `response.get("provenance")`. A value may have no page or source text. |
| `options` | A dict of extraction options, passed to the API as is (see the [extract reference](https://talonic.com/docs/api/post-extract)) |
| `content_type` | Overrides the file type the SDK derives from the file extension |

Write the schema as a JSON Schema object with `type: "object"` and `properties`. If you leave out `required`, the SDK marks every property as required, so no field is silently skipped. Passing the wrong combination of arguments raises `ExtractInputError` before any request is sent.

To reuse a schema, save it once and refer to it by id:

```python
schema = client.schemas.create(name="Invoice", definition=SCHEMA).data
client.extract(file_path="invoice.pdf", schema_id=schema["id"])
```

## Read the original schema result after a correction

Which amount did an earlier report use? The capture now says GBP 95. The original schema result still says GBP 85. Its page citation gives you a way to check the difference.

Try [read_saved_invoice.py](https://github.com/talonicdev/talonic-python/blob/main/examples/read_saved_invoice.py) with the latest SDK. It makes two GET requests against a local mock. It needs no credentials and never submits a document.

```bash
python -m pip install --upgrade talonic
python read_saved_invoice.py
```

In your project, keep the extraction ID and request ID together from a **completed schema extraction** that returned a saved result link. Use them with the same authorized workspace. The following example makes a live read.

```python
from talonic import TalonicNotFoundError

if response.get("status") != "complete" or not (response.get("links") or {}).get("result"):
    raise ValueError("Confirm a saved schema result before reading it")
request_id = response.get("request_id")
if not isinstance(request_id, str) or not request_id.strip():
    raise ValueError("Missing original request ID")
try:
    original = client.extractions.get(
        response["extraction_id"], request_id=request_id, include_provenance=True
    ).data
except TalonicNotFoundError as exc:
    raise RuntimeError("Cannot verify this saved run. Check access and both IDs.") from exc
if original.get("status") != "complete":
    raise RuntimeError("The original result is incomplete")
values = original["data"]
evidence = original.get("provenance") or {}
```

With `AsyncTalonic`, await `client.extractions.get(...)` before accessing `.data`. Omitting `request_id` requests the current capture. Providing one selects that stored run. The SDK raises `TalonicError` with code `EXTRACTION_RESULT_MISMATCH` if the server responds with different or missing IDs. Never substitute the current capture for a missing original. Evidence can be absent, and a citation can disagree with the extracted amount. Check the page before relying on it.

## Long documents

An [accepted extraction](https://talonic.com/docs/api/post-extract) can return HTTP 202 and `processing`. Save the document ID and the request ID. Poll [document status](https://talonic.com/docs/api/get-document) at intervals with a deadline. An extraction uses `complete` while a document uses `completed`. Check the status again on the saved result before reading its fields.

```python
# One poll using the document ID from the accepted response.
document_id = response["document"]["id"]
document = client.documents.get(document_id).data
if document["status"] == "completed":
    capture = client.extractions.get(document_id, include_provenance=True).data
    if capture.get("status") == "complete":
        print(capture["data"])
elif document["status"] == "error":
    raise RuntimeError("Document processing failed")
```

This reads the current capture. A pending request ID alone does not establish that the server saved a separate schema result. Confirm the fields and source before relying on them. If several requests share a document and you cannot identify the intended result, stop for review. The [data-only export](https://talonic.com/docs/api/get-extraction-fields) omits field evidence.

The request timeout defaults to 300 seconds. A timeout does not tell you whether the upload arrived. Check the original request and document before retrying. Never choose a document by filename alone.

## Async client

`AsyncTalonic` has the same methods as `Talonic`; every call is awaited.

```python
import asyncio

from talonic import AsyncTalonic


async def main() -> None:
    async with AsyncTalonic() as client:
        first, second = await asyncio.gather(
            client.extract(file_path="invoice-1.pdf", schema=SCHEMA),
            client.extract(file_path="invoice-2.pdf", schema=SCHEMA),
        )
        for result in (first, second):
            response = result.data
            if response.get("status") == "complete":
                print(response["data"])
            elif response.get("status") == "processing":
                print("Pending", response["document"]["id"])
            else:
                print("No completed extraction")


asyncio.run(main())
```

Both clients work as context managers. Outside a `with` block, call `client.close()` when you are done (`await client.aclose()` on the async client).

## API overview

| Area | Methods |
| --- | --- |
| Client | `extract()`, `search()` |
| `client.documents` | `list`, `get`, `get_markdown`, `re_extract`, `delete`, `filter` |
| `client.extractions` | `list`, `get`, `get_data`, `patch` |
| `client.fields` | `list`, `get`, `similar` |
| `client.schemas` | `list`, `get`, `create`, `update`, `delete` |
| `client.jobs` | `create`, `list`, `get`, `get_results`, `cancel` |
| `client.credits` | `get_balance` |
| `client.pricing` | `get` |
| `client.usage` | `get_by_function` |
| `client.webhooks` | `test`, `deliveries`, `delivery` ([needs a matching server](#test-a-webhook-and-read-its-receipt)) |

For JavaScript, check the installed version of [`@talonic/node`](https://github.com/talonicdev/talonic-node). The full HTTP API is documented at [talonic.com/docs/api](https://talonic.com/docs/api).

## Recipes

```python
# Search across documents, field values, schemas and fields
hits = client.search("indemnification", limit=5).data
hits["documents"]

# List every completed document. Keep the filters and order the same on each page.
# Extractions and jobs page the same way.
query = {"limit": 100, "status": "completed", "order": "desc"}
page = client.documents.list(**query).data
documents = list(page["data"])
while cursor := page["pagination"]["next_cursor"]:
    page = client.documents.list(**query, cursor=cursor).data
    documents.extend(page["data"])

# Read a document's text as markdown
markdown = client.documents.get_markdown(document_id).data["markdown"]

# Filter documents by an extracted value. Search returns the fields that match
# a query; the ones marked "filterable" can be used in a condition.
field = next(f for f in client.search("total amount").data["fields"] if f["filterable"])
matches = client.documents.filter(
    conditions=[{"fieldId": field["id"], "operator": "gt", "value": 1000}],
    page=1,
    limit=50,
).data
matches["total"], matches["data"]

# Correct extracted values
client.extractions.patch(extraction_id, corrections={"vendor_name": "Musterfirma AG"})

# Export an extraction as CSV text
csv_text = client.extractions.get_data(extraction_id, format="csv")

# Run a saved schema over many stored documents as one batch job
job = client.jobs.create(schema_id=schema_id, document_ids=[doc_a, doc_b], name="March batch").data
client.jobs.get(job["id"]).data["status"]
client.jobs.get_results(job["id"]).data["data"]

# Credits: what is left, where they went, what things cost
client.credits.get_balance().data["balance_credits"]
client.usage.get_by_function(30).data["by_function"]
client.pricing.get().data["units"]
```

Document, extraction and job lists accept a `limit` from 1 to 100. Pass `next_cursor` back exactly as received. A null cursor marks the last page. `documents.filter()` uses a `page` number starting at 1 and accepts a `limit` up to 500.

### Test a webhook and read its receipt

Check that a registered webhook works before a real event depends on it. These are candidate routes and require a Talonic server that provides them. A server without them typically answers `404`, which raises `TalonicNotFoundError`. A missing webhook or receipt raises the same error.

```python
import os

# Save this key before the first call. Use the same key for every retry of this test.
key = os.environ["WEBHOOK_TEST_KEY"]
receipt = client.webhooks.test(webhook_id, idempotency_key=key).data

# Read the receipt again later
receipt = client.webhooks.delivery(webhook_id, receipt["delivery_id"]).data
print(receipt["status"], receipt["http_status"], receipt["failure_reason"])

# Read the delivery history
page = client.webhooks.deliveries(webhook_id, limit=20).data
receipts = list(page["data"])
while cursor := page["pagination"]["next_cursor"]:
    page = client.webhooks.deliveries(webhook_id, limit=20, cursor=cursor).data
    receipts.extend(page["data"])
```

- `test()` sends a `webhook.test` event to the URL registered on an active webhook. It accepts no other URL or payload and leaves the subscribed events unchanged. A workspace can send 5 tests per 10 minutes.
- An accepted test returns HTTP 202. Read `status` on the receipt for the outcome: `pending`, `unknown`, `failed` or `delivered`.
- `unknown` means the event may have arrived. Check your receiver and read the receipt again. A new key sends another event.
- The key is 1 to 64 visible ASCII characters without spaces. Automatic retries send the same key, and the server uses it to return the original test.
- Reading receipts needs the events read scope. Sending a test needs the events write scope and permission to manage integrations.
- An invalid ID, limit, cursor or key raises `TalonicValidationError` before any request is sent.

If the service accepts a test but its reply is empty, malformed or belongs to another webhook, the SDK reports `WEBHOOK_TEST_UNCONFIRMED`. The receiver may already have the event. Keep the same idempotency key when checking again.

`WebhookReceipt` and `WebhookReceiptPage` can be imported from `talonic` for type annotations.

## Command line

Installing the package adds a `talonic` command. It prints JSON to stdout and errors to stderr. Workspace commands read `TALONIC_API_KEY`. `sample` and `inspect-csv` work without it.

```bash
talonic extract ./invoice.pdf --schema '{"type":"object","properties":{"vendor_name":{"type":"string"},"total_amount":{"type":"number"}}}' --pretty
talonic extract --document-id <id> --schema-id <id>
talonic search "indemnification clauses" --limit 5
talonic documents list --limit 20 --status completed
talonic documents markdown <id>
talonic extractions get <id> --format csv
talonic schemas list
talonic credits balance
talonic --help
```

Exit codes: `0` on success, `1` when the API returns an error, `2` for a usage mistake.

If `@talonic/node` is also installed globally, both provide a `talonic` command and the one first on your `PATH` wins. `python -m talonic` always runs this one.

## Configuration

```python
client = Talonic(
    api_key="tlnc_...",  # default: the TALONIC_API_KEY environment variable
    base_url="https://api.talonic.com",  # default; or the TALONIC_BASE_URL environment variable
    timeout=60.0,  # seconds per request
    extract_timeout=300.0,  # seconds for extract(), which waits while the document is read
    max_retries=3,  # retries after the first attempt
)
```

The SDK normally retries `429`, `500` to `504`, network errors and timeouts. Set `max_retries=0` to turn retries off. If the API marks an error as non-retryable, the SDK raises it immediately.

`Retry-After` tells the SDK how long to wait, as a number of seconds or an HTTP date. Zero seconds allows an immediate retry. A delay over 60 seconds raises the error immediately and `retry_after_seconds` carries the requested delay. The limit applies to each wait. A call with multiple attempts can take longer. Without a usable value, or when the date has passed, the SDK uses exponential backoff with random jitter capped at 16 seconds.

If reading an accepted job raises `TalonicRateLimitError`, keep the job ID and read the same job again after `retry_after_seconds`. If that value is `None`, check `rate_limit.reset_at` when `rate_limit` is present. Creating another job starts new work.

`extract()` has a separate `extract_timeout` for each attempt. Without an idempotency key it only retries an eligible `429` or a failure to establish a connection. A gateway can send a `503` after the upload arrived. After a lost reply, check the [original operation](#long-documents) before starting more work.

### Recover an interrupted upload

For jobs that need automatic recovery, save a unique key with the job before the first request. Use the same key for the same file, schema and options in both the sync and async clients. Start a new job with a new key. Python accepts 1 to 64 visible ASCII characters without spaces.

```python
import os
from talonic import Talonic

# Set this from the saved job. A missing key stops this example before the upload.
key = os.environ["TALONIC_OPERATION_KEY"]
with Talonic() as client:
    result = client.extract(
        file_path="invoice.pdf",
        schema={"type": "object", "properties": {"total": {"type": "number"}}},
        idempotency_key=key,
    ).data
```

With a key the client can retry an eligible server error, a lost reply or `409 idempotency_request_in_progress`. The usual retry count and delay limits still apply. If the result is `processing`, follow the [polling steps](#long-documents). If the server returns `409 idempotent_result_unavailable`, the SDK stops. Check the `document_id` and `request_id` on `TalonicValidationError`. Only start a new extraction if it is needed. Use the existing document ID and a new key for that new operation. See [replay behavior](https://talonic.com/docs/idempotency).

## Errors

Every failure raises a subclass of `TalonicError`:

| Exception | Raised for |
| --- | --- |
| `TalonicAuthError` | `401`, `403`: missing, invalid or under-scoped key |
| `TalonicNotFoundError` | `404` |
| `TalonicValidationError` | `400`, `409`, `413`, `422`: the request was rejected |
| `TalonicRateLimitError` | `429`, after retries ran out or when the requested wait is over 60 seconds |
| `TalonicServerError` | `5xx`, after retries ran out |
| `TalonicNetworkError` | DNS, connection or TLS failures |
| `TalonicTimeoutError` | The request took longer than `timeout` |
| `TalonicError` | Anything else, for example `402` when the workspace is out of credits |

```python
from talonic import Talonic, TalonicError, TalonicRateLimitError

try:
    client.extract(file_path="invoice.pdf", schema=SCHEMA)
except TalonicRateLimitError as exc:
    print("Rate limited. Resets at", exc.rate_limit.reset_at if exc.rate_limit else "unknown")
except TalonicError as exc:
    print(f"{exc.code} (status {exc.status}, request {exc.request_id}): {exc.message}")
```

Each error carries `message`, `status`, `code` and `request_id`. Quote the `request_id` when you contact support.

## Rate limits and cost

Talonic meters usage in credits. Workspaces on a self-serve plan also have daily request limits ([details](https://talonic.com/docs/rate-limits)).

- `result.cost` is set on calls that have a price, such as `extract()`. `cost_credits` and `cost_eur` are the price of the call, `balance_credits` the workspace balance. On a self-serve workspace the price is deducted from the balance. On a workspace billed by contract it is reported but not deducted, so the balance does not move.
- `result.rate_limit` holds `limit`, `remaining` and `reset_at` (the next reset, as Unix seconds; limits reset at midnight UTC) when the workspace has a daily request limit. Workspaces without one get no rate-limit information and the value is `None`, so check before reading it.
- `client.credits.get_balance()` returns the current balance, and `client.pricing.get()` the public price list.

## Known limitations

- `extract()` needs a `schema` or a `schema_id`.
- Responses are plain dicts in `.data`. Pydantic models generated from the API specification ship under `talonic._models`, but they are not wired into the client yet and their names may change between releases.
- A very long document can outlast the connection before the answer arrives. [Long documents](#long-documents) shows how to pick it up without uploading it again.
- The `is_not_empty` filter reads stored values. Right after an extraction, allow a few seconds before a new document shows up.
- The SDK covers the core of the API. Broader coverage is planned for 0.2.

## Examples

Runnable scripts are in [`examples/`](https://github.com/talonicdev/talonic-python/tree/main/examples):

| Script | What it shows |
| --- | --- |
| [`review_invoice.py`](https://github.com/talonicdev/talonic-python/blob/main/examples/review_invoice.py) | Offline invoice review using a mocked response |
| [`review_csv_join.py`](https://github.com/talonicdev/talonic-python/blob/main/examples/review_csv_join.py) | Check missing and repeated records before summing amounts from two exports |
| [`extract_invoice.py`](https://github.com/talonicdev/talonic-python/blob/main/examples/extract_invoice.py) | One document in, structured values out |
| [`async_batch.py`](https://github.com/talonicdev/talonic-python/blob/main/examples/async_batch.py) | Several documents in parallel with `AsyncTalonic` |
| [`search_and_filter.py`](https://github.com/talonicdev/talonic-python/blob/main/examples/search_and_filter.py) | Search, cursor paging and filtering; read-only |

## Documentation and support

- API reference: [talonic.com/docs/api](https://talonic.com/docs/api)
- Guides: [quick start](https://talonic.com/docs/quickstart), [authentication](https://talonic.com/docs/authentication), [schema formats](https://talonic.com/docs/schema-formats), [errors](https://talonic.com/docs/errors), [rate limits](https://talonic.com/docs/rate-limits)
- Release notes: [CHANGELOG.md](https://github.com/talonicdev/talonic-python/blob/main/CHANGELOG.md)
- Bugs and feature requests: [GitHub issues](https://github.com/talonicdev/talonic-python/issues)
- Security reports: see [SECURITY.md](https://github.com/talonicdev/talonic-python/blob/main/SECURITY.md); please do not open a public issue

## Contributing

Setup, checks and the release process are described in [CONTRIBUTING.md](https://github.com/talonicdev/talonic-python/blob/main/CONTRIBUTING.md). In short:

```bash
git clone https://github.com/talonicdev/talonic-python
cd talonic-python
npm ci              # fetches the API specification the models are generated from
make install        # editable install with dev dependencies and the pre-commit hook
make check          # everything CI runs: lint, types, spec drift, tests, build
```

## License

MIT (c) Talonic GmbH

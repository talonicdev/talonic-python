# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Send a test event to a registered webhook with `webhooks.test()` and read its receipt with `webhooks.delivery()` or `webhooks.deliveries()` on both clients. Every retry of a test keeps the caller's idempotency key. These candidate routes require a matching Talonic server.

### Fixed

- The SDK honors `Retry-After` when it is an HTTP date. A date more than 60 seconds away raises immediately with the wait in `retry_after_seconds`. Previously the SDK ignored the date and could retry too early.
- The README paging example keeps its filters on every page and stops at the last one.

## [0.1.10] - 2026-12-23

### Added

- Both Python clients accept `idempotency_key` on `extract()`. Supply a saved key on the first attempt to recover from a lost reply or a busy operation. A missing stored result stops retries and returns the request and document IDs on the error.

### Fixed

- An extraction without a key now stops on HTTP 503. A gateway may have lost the response after the document arrived.

## [0.1.9] - 2026-12-23

### Fixed

- The SDK honors numeric `Retry-After` delays from zero to 60 seconds per wait. Longer delays raise immediately, with the requested seconds in `retry_after_seconds` on `TalonicRateLimitError` and `TalonicServerError`.

## [0.1.8] - 2026-12-22

### Added

- Read one saved schema result with `extractions.get(id, request_id=...)` and opt into field evidence with `include_provenance=True` on both clients. The offline example compares a saved invoice with its corrected capture.

## [0.1.7] - 2026-12-22

### Added

- Verify a fictional work order against the public MCP sample with `talonic sample`. Inspect fields and check joins offline with `talonic inspect-csv`. Neither command requires an API key.

## [0.1.6] - 2026-12-22

### Added

- Check the file fingerprints and row counts in a local CSV join report with `examples/review_csv_join.py`. No SDK, new dependency or account is required.

## [0.1.5] - 2026-12-21

### Changed

- Added an offline invoice review example. Live examples check extraction status before reading fields and the invoice example flags missing source evidence.

## [0.1.4] - 2026-12-01

### Changed

- `extract()` is sent again only when the API clearly did not start working on it: on `429`, on `503`, or when the connection could not be made. It is no longer retried after a `500`, `502` or `504` or after a connection that broke mid-request, because a gateway can answer that way while the upload is already being processed, and each retry uploaded the document again. Every other call is retried as before.

## [0.1.3] - 2026-12-01

### Fixed

- `result.rate_limit` and `TalonicRateLimitError.rate_limit` are filled in when the API sends rate-limit headers. The API sends the reset time as an ISO 8601 timestamp, which the SDK could not read, so both were always `None`. `reset_at` is still Unix seconds.

### Documentation

- "Long documents": `extract()` always answers in the same call. The README described a background mode for documents over five pages, taken from an outdated part of the API specification; the API has no such threshold. Checked against the live API with an eight-page document.
- `result.cost` is the price of a call: deducted on self-serve workspaces, reported but not deducted on workspaces billed by contract.
- `result.rate_limit` is only set for workspaces with a daily request limit.

## [0.1.2] - 2026-12-01

### Fixed

- Links in the README (examples, changelog, contributing guide, security policy) work on the PyPI project page; they were relative and only resolved on GitHub. A test now keeps the README free of relative links. No code change.

## [0.1.1] - 2026-12-01

### Changed

- `extract()` waits up to 300 seconds by default instead of 60. The new client option `extract_timeout` sets it; every other call keeps `timeout` (60 seconds).
- `extract()` is not sent again after it timed out. Before, a slow extraction was retried and the same file was uploaded a second time. A timeout while connecting, a `429` and a `500` to `504` response are retried as before.

### Fixed

- The package's import and version checks run with the test suite again (the file was never collected).

### Documentation

- README rewritten: API key setup, document sources, background processing, recipes, command line, retries, errors, rate limits and cost. The PyPI page shows it from this release on.
- Runnable scripts and a sample document in `examples/`.
- `CONTRIBUTING.md` (setup, checks, generated models, release process) and `SECURITY.md` (how to report a vulnerability).
- The project links on PyPI include the changelog.

## [0.1.0] - 2026-12-01

First public release. Mirrors `@talonic/node@0.1.24`: 28 operations with both a sync (`Talonic`) and an async (`AsyncTalonic`) client, plus a `talonic` CLI.

### Added

- `extract()` and `search()` on the client; `documents`, `extractions`, `fields`, `jobs`, `schemas`, `credits` resources.
- `pricing.get()`: the public credit pricing catalog (`GET /v1/pricing`).
- `usage.get_by_function(days)`: per-function credit consumption (`GET /v1/usage/credits`).
- `extract()` accepts `instructions`, `options`, `content_type` and a JSON-string `schema`, next to `include_markdown` / `include_provenance`.
- List filters the API supports: `order` everywhere, `status` / `after` / `before` on extractions and jobs, `search` / `limit` / `cursor` on schemas.
- `python -m talonic` runs the CLI regardless of PATH order.
- Hybrid build: Pydantic v2 response models generated from `@talonic/docs/openapi.json` (spec 0.21.102) via `datamodel-code-generator`; hand-written transport, resources and CLI.
- PyPI Trusted Publisher (OIDC), no long-lived secrets. A release runs the same checks as CI before anything is uploaded.
- CI: lint (`ruff`), typecheck (`mypy --strict`), spec-drift check, tests on Python 3.10 to 3.14, Ubuntu and macOS.

### Fixed before release

Found by auditing every call against the Node SDK and the API's request validation.

- `search()` sent the query as `query`; the API reads `q`, so every search came back empty.
- `extract()` now always sends multipart form fields. The JSON body used for `file_url` / `document_id` was rejected (the API validates `schema` as a JSON string), and `include_markdown=True` was sent as `"True"`, which the API rejects (it accepts only `"true"` / `"false"`).
- Upload content types come from a fixed extension table instead of the host's `mimetypes` database, which varies by OS and Python version.
- `extractions.patch()` sends the flat `{field: value}` map the API expects, not a `corrections` wrapper (which would have been stored as a field called `corrections`). The list form `[{"field": ..., "value": ...}]` is still accepted and flattened.
- `documents.filter()` sends `fieldId`, `page` and `source_id`; it sent `cursor` and `source_connection_id`, which the API silently drops.
- `fields.list()` filters by `cluster_id` (was `cluster`, silently ignored).
- `jobs.create()` no longer requires `document_ids` (omit it to run over every completed document) and accepts `name`; `include_provenance` was never an API parameter.
- `documents.re_extract()` and `fields.similar()` no longer take parameters the API ignores.
- `extractions.get_data(format="csv")` goes through the normal transport, so failures raise `TalonicError` subclasses and are retried like any other call.
- Error mapping understands every shape the API returns (flat, nested, and `{error: "<code>", message}`), joins validation message lists, falls back to the `x-request-id` header, and no longer crashes on a non-object error body.
- CLI commands print a one-line error and exit 1 on any API failure instead of a traceback.
- Generated models import without the optional `email-validator` package.
- Test suite runs on current `pytest-asyncio` (the unset loop-scope warning was fatal under `filterwarnings = error`).

### Known limitations (v0.1.0)

- `extract()` requires either a `schema` or a `schema_id` (auto-populates `required` from `properties` when missing, the same guardrail as `@talonic/node`).
- `is_not_empty` filter checks materialized values; expect a few seconds' lag after extraction for batch documents.
- Responses are returned as plain dicts in `.data`; the generated Pydantic models are available under `talonic._models` but are not wired into the client yet.
- API coverage matches the Node SDK (a small part of the full API); broader coverage is planned for v0.2.

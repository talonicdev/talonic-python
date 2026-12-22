"""Talonic CLI built on Typer.

Only workspace commands use TALONIC_API_KEY. JSON to stdout, errors to stderr.
Exit codes 0 (ok) / 1 (failed) / 2 (usage)."""

from __future__ import annotations

import functools
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer

from talonic import Talonic, __version__
from talonic._inspect_csv import InspectionError, inspect_csv
from talonic._sample import SampleError, work_order
from talonic.errors import TalonicError

app = typer.Typer(
    help="Verify a sample, check local CSVs or extract structured data from documents.",
    no_args_is_help=True,
)
schemas_app = typer.Typer(help="Schema management")
docs_app = typer.Typer(help="Document operations")
extractions_app = typer.Typer(help="Extraction operations")
credits_app = typer.Typer(help="Credit balance")
app.add_typer(schemas_app, name="schemas")
app.add_typer(docs_app, name="documents")
app.add_typer(extractions_app, name="extractions")
app.add_typer(credits_app, name="credits")


def _emit(value: Any, *, pretty: bool = False) -> None:  # noqa: ANN401
    if isinstance(value, str):
        sys.stdout.write(value)
        if not value.endswith("\n"):
            sys.stdout.write("\n")
    else:
        sys.stdout.write(json.dumps(value, indent=2 if pretty else None, default=str))
        sys.stdout.write("\n")


def _fail(message: str, status: int = 1) -> None:
    sys.stderr.write(message + "\n")
    raise typer.Exit(code=status)


_F = TypeVar("_F", bound=Callable[..., None])


def _command(fn: _F) -> _F:
    """Turn any SDK error into a one-line stderr message and exit code 1 (no traceback)."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> None:  # noqa: ANN401
        try:
            fn(*args, **kwargs)
        except TalonicError as exc:
            detail = f" [{exc.code}]" if exc.code else ""
            _fail(f"error: {exc}{detail}")

    return wrapper  # type: ignore[return-value]


def _client() -> Talonic:
    return Talonic()


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", help="Print version and exit"),
) -> None:
    if version:
        _emit(f"talonic {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        _emit(ctx.get_help())


@app.command("sample")
def sample(pretty: bool = typer.Option(False, "--pretty")) -> None:
    """Verify a fictional work order on the public Talonic MCP server. No key required."""
    try:
        _emit(work_order(), pretty=pretty)
    except SampleError as exc:
        _fail(f"error: {exc}")


@app.command("inspect-csv")
def inspect_local(
    first: Annotated[Path, typer.Argument(help="Local UTF-8 CSV with a header.")],
    second: Annotated[Path | None, typer.Argument(help="Second CSV for possible joins.")] = None,
    pretty: bool = typer.Option(False, "--pretty"),
) -> None:
    """Inspect one or two local CSV files offline. Keep the report private."""
    try:
        _emit(inspect_csv(first, second), pretty=pretty)
    except InspectionError as exc:
        _fail(f"error: {exc}")


# === schemas ===
@schemas_app.command("list")
@_command
def schemas_list(pretty: bool = typer.Option(False, "--pretty")) -> None:
    _emit(_client().schemas.list().data, pretty=pretty)


@schemas_app.command("get")
@_command
def schemas_get(schema_id: str, pretty: bool = typer.Option(False, "--pretty")) -> None:
    _emit(_client().schemas.get(schema_id).data, pretty=pretty)


@schemas_app.command("delete")
@_command
def schemas_delete(schema_id: str) -> None:
    _emit(_client().schemas.delete(schema_id).data)


# === documents ===
@docs_app.command("list")
@_command
def docs_list(
    limit: int | None = typer.Option(None),
    status: str | None = typer.Option(None),
    search: str | None = typer.Option(None),
    pretty: bool = typer.Option(False, "--pretty"),
) -> None:
    _emit(_client().documents.list(limit=limit, status=status, search=search).data, pretty=pretty)


@docs_app.command("get")
@_command
def docs_get(document_id: str, pretty: bool = typer.Option(False, "--pretty")) -> None:
    _emit(_client().documents.get(document_id).data, pretty=pretty)


@docs_app.command("markdown")
@_command
def docs_markdown(document_id: str) -> None:
    r = _client().documents.get_markdown(document_id).data
    _emit(r.get("markdown", "") if isinstance(r, dict) else r)


@docs_app.command("delete")
@_command
def docs_delete(document_id: str) -> None:
    _emit(_client().documents.delete(document_id).data)


# === extractions ===
@extractions_app.command("get")
@_command
def extractions_get(
    extraction_id: str,
    format: str | None = typer.Option(None, "--format"),
    pretty: bool = typer.Option(False, "--pretty"),
) -> None:
    client = _client()
    if format == "csv":
        _emit(client.extractions.get_data(extraction_id, format="csv"))
    else:
        _emit(client.extractions.get_data(extraction_id).data, pretty=pretty)


# === credits ===
@credits_app.command("balance")
@_command
def credits_balance(pretty: bool = typer.Option(False, "--pretty")) -> None:
    _emit(_client().credits.get_balance().data, pretty=pretty)


# === extract ===
@app.command()
@_command
def extract(
    file: str | None = typer.Argument(None),
    file_url: str | None = typer.Option(None, "--file-url"),
    document_id: str | None = typer.Option(None, "--document-id"),
    schema: str | None = typer.Option(None, help="Inline JSON schema"),
    schema_id: str | None = typer.Option(None, "--schema-id"),
    instructions: str | None = typer.Option(None, help="Free-text guidance for the extraction"),
    pretty: bool = typer.Option(False, "--pretty"),
) -> None:
    parsed_schema: dict[str, Any] | None = None
    if schema is not None:
        try:
            parsed_schema = json.loads(schema)
        except ValueError:
            parsed_schema = None
        if not isinstance(parsed_schema, dict):
            _fail("error: --schema must be a JSON object", status=2)
    result = _client().extract(
        file_path=file,
        file_url=file_url,
        document_id=document_id,
        schema=parsed_schema,
        schema_id=schema_id,
        instructions=instructions,
    )
    _emit(result.data, pretty=pretty)


# === search ===
@app.command()
@_command
def search(
    query: str,
    limit: int | None = typer.Option(None),
    pretty: bool = typer.Option(False, "--pretty"),
) -> None:
    _emit(_client().search(query, limit=limit).data, pretty=pretty)

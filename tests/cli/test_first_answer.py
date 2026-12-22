"""Public sample proof and local file checks, with no live workspace requests."""

import json
import os

import httpx
import pytest
import respx
from typer.testing import CliRunner

from examples import review_csv_join
from talonic import _inspect_csv
from talonic.cli import app

runner = CliRunner()
url = "https://mcp.talonic.com/sample"


def answer():
    paths = ["Maintenance/jobs", "Maintenance/issues", "Property/properties"]
    issue = {"path": paths[0], "record": 1, "ref": "IssueId", "key": "IssueId"}
    home = {"path": paths[1], "record": 1, "ref": "PropertyRef", "key": "Property ID"}
    evidence = [
        {
            "path": paths[0],
            "record": 1,
            "via": None,
            "cells": {"JobRef": "WO-50480", "IssueId": "FX-101839", "other": "ignore-me"},
        },
        {
            "path": paths[1],
            "record": 1,
            "via": issue,
            "cells": {"IssueId": "FX-101839", "PropertyRef": "PRP-21346"},
        },
        {"path": paths[2], "record": 448, "via": home, "cells": {"Property ID": "PRP-21346"}},
    ]
    structured = {
        "synthetic": True,
        "snapshot": "0aecfeca15f27061786acace56c8d9a9e942760fd6a6ac7b76ad6e84a5e3bef7",
        "next": None,
        "direct": 1,
        "total": 3,
        "evidence": evidence,
    }
    return {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": structured}}


@pytest.mark.parametrize("sse", [False, True])
def test_sample_verifies_answer_without_credentials(monkeypatch, sse):
    monkeypatch.setenv("TALONIC_API_KEY", "never-load-this")
    monkeypatch.setenv("TALONIC_BASE_URL", "https://workspace.invalid")
    monkeypatch.setattr("talonic.cli._client", lambda: pytest.fail("workspace client"))
    reply = answer()
    response = (
        httpx.Response(
            200,
            text="event: message\r\ndata: " + json.dumps(reply) + "\r\n\r\n",
            headers={"Content-Type": "text/event-stream; charset=utf-8"},
        )
        if sse
        else httpx.Response(200, json=reply)
    )
    with respx.mock() as mock:
        route = mock.post(url).mock(return_value=response)
        run = runner.invoke(app, ["sample", "--pretty"])
        assert run.exit_code == 0, run.exception
        assert len(mock.calls) == 1
        request = route.calls[0].request
        assert "authorization" not in request.headers and "cookie" not in request.headers
        assert "never-load-this" not in str(request.headers)
        assert json.loads(request.content) == {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "talonic_sample_trace", "arguments": {"value": "WO-50480"}},
        }
    data = json.loads(run.stdout)
    assert data["synthetic"] is True and data["source"] == url
    assert [data[k] for k in ("work_order", "issue", "property")] == [
        "WO-50480",
        "FX-101839",
        "PRP-21346",
    ]
    assert [x["record"] for x in data["evidence"]] == [1, 1, 448]
    assert "ignore-me" not in run.stdout


@pytest.mark.parametrize(
    "fields, value",
    [
        (["id"], True),
        (["error"], "unsafe"),
        (["result", "isError"], True),
        (["result", "structuredContent", "direct"], True),
        (["result", "structuredContent", "next"], "cursor"),
        (["result", "structuredContent", "snapshot"], "different"),
        (["result", "structuredContent", "synthetic"], False),
        (["result", "structuredContent", "total"], 3.0),
        (["result", "structuredContent", "evidence"], []),
        (["result", "structuredContent", "evidence", 2, "via", "ref"], "unsafe"),
        (["result", "structuredContent", "evidence", 1, "via", "record"], True),
        (["result", "structuredContent", "evidence", 1, "cells", "IssueId"], "unsafe"),
        (["result", "structuredContent", "evidence", 1, "cells", "PropertyRef"], None),
        (["result", "structuredContent", "evidence", 0, "path"], "unsafe"),
    ],
)
def test_sample_rejects_an_unverified_answer(fields, value):
    body = answer()
    target = body
    for field in fields[:-1]:
        target = target[field]
    target[fields[-1]] = value
    with respx.mock() as mock:
        mock.post(url).respond(200, json=body)
        run = runner.invoke(app, ["sample"])
    assert run.exit_code == 1 and not run.stdout
    assert "did not match" in run.stderr and "unsafe" not in run.stderr


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"Location": "https://workspace.invalid"}),
        httpx.Response(429, text="unsafe"),
        httpx.Response(503, text="unsafe"),
        httpx.Response(200, text=json.dumps(answer())),
        httpx.Response(200, content=b"\xff", headers={"Content-Type": "application/json"}),
        httpx.Response(200, text="unsafe" * 8000, headers={"Content-Type": "application/json"}),
        httpx.Response(
            200, text="data: {}\ndata: {}", headers={"Content-Type": "text/event-stream"}
        ),
        httpx.ReadTimeout("unsafe"),
    ],
)
def test_sample_fails_closed_without_following_redirects_or_leaking_errors(response):
    with respx.mock() as mock:
        mock.post(url).mock(side_effect=[response])
        run = runner.invoke(app, ["sample"])
        assert len(mock.calls) == 1
    assert run.exit_code == 1 and not run.stdout
    assert run.stderr.startswith("error: ") and "unsafe" not in run.stderr


def run_files(*paths):
    with respx.mock() as mock:
        result = runner.invoke(app, ["inspect-csv", *(str(path) for path in paths)])
        assert not mock.calls
        return result


def test_offline_records_and_joins(tmp_path, monkeypatch):
    monkeypatch.delenv("TALONIC_API_KEY", raising=False)
    monkeypatch.setattr("talonic.cli._client", lambda: pytest.fail("workspace client"))
    a, b = tmp_path / "private-a", tmp_path / "private-b"
    left = b"Code,Units\nA,10\nB,4\n,20\nC,8\n"
    right = b"Reference,State\nB,Open\nA,Closed\nA,Open\nD,Open\n"
    a.write_bytes(left)
    b.write_bytes(right)
    run = run_files(a, b)
    assert run.exit_code == 0, run.exception
    assert "private-a" not in run.stdout and "Closed" not in run.stdout
    report = json.loads(run.stdout)
    assert report["left"]["records"] == 4 and report["right"]["records"] == 4
    assert report["right"]["columns"][0]["first_duplicate_pairs"] == [[2, 3]]
    assert report["left"]["columns"][0]["first_blank_records"] == [3]
    assert report["overlapping_pairs"] == 1
    (pair,) = report["candidates"]
    assert pair["matched_cardinality"] == "one_to_many" and pair["inner_join_rows"] == 3
    assert pair["first_multiplied_left"] == [{"record": 1, "copies": 2}]
    assert pair["first_unmatched_left"] == [3, 4] and pair["first_unmatched_right"] == [4]
    assert review_csv_join.review(report, left, right) == 2
    assert review_csv_join.review(report, right, left) == 1
    assert left == a.read_bytes() and right == b.read_bytes()


def test_single_export_and_unknown_fields(tmp_path):
    a, b = tmp_path / "aufnahme", tmp_path / "review"
    left = '\ufeffKürzel,Kommentar\r\n01,"erste Zeile\r\nzweite"\r\n\r\n1,test\r\n'.encode()
    right = b"Referencia,Valor\n1,12\n01,19\n"
    a.write_bytes(left)
    b.write_bytes(right)
    run = run_files(a)
    report = json.loads(run.stdout)
    assert "zweite" not in run.stdout and "right" not in report and "candidates" not in report
    assert report["left"]["records"] == 2
    assert report["left"]["columns"][0]["name"] == "Kürzel"
    paired = json.loads(run_files(a, b).stdout)
    assert paired["one_to_one_pairs"] == 1
    assert review_csv_join.review(paired, left, right) == 0
    b.write_text("Referencia\n 1\nX\n")
    assert not json.loads(run_files(a, b).stdout)["candidates"]


def test_escaped_quotes_in_headers_and_multiline_values(tmp_path):
    a = tmp_path / "measurements.csv"
    a.write_bytes(b'"Size ""in""",Notes\r\n"5""","one ""part""\r\nand another"\r\n')
    run = run_files(a)
    assert run.exit_code == 0
    left = json.loads(run.stdout)["left"]
    assert left["columns"][0]["name"] == 'Size "in"' and left["records"] == 1


def test_many_to_many_and_bounds(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("Item\nX\nX\nY\n \n")
    b.write_text("Article\nX\nX\nX\n \n")
    pair = json.loads(run_files(a, b).stdout)["candidates"][0]
    assert pair["matched_cardinality"] == "many_to_many"
    assert (pair["inner_join_rows"], pair["unmatched_left"], pair["unmatched_right"]) == (6, 2, 1)
    assert pair["extra_left_copies"] == 4 and pair["extra_right_copies"] == 3
    for path in (a, b):
        path.write_text("a,b,c,d,e\n" + "X,X,X,X,X\n" * 23)
    report = json.loads(run_files(a, b).stdout)
    assert report["truncated"] and report["overlapping_pairs"] == 25
    assert len(report["candidates"]) == 20
    assert len(report["candidates"][0]["first_multiplied_left"]) == 5


@pytest.mark.parametrize(
    "text",
    [
        b"invalid\xff",
        b"key\n\x00",
        b"a,,c\n",
        b"a,a\n",
        b"key,amount\nx\n",
        b'key\n"unclosed\n',
        b'key\n5"\n',
        b'key,note\r\n1,open"now"\r\n',
        b"a" * 257 + b"\n",
        b"key\n" + b"ab\n" * 2001,
        b",".join(str(i).encode() for i in range(65)),
    ],
)
def test_bad_files_no_partial_results_or_paths(tmp_path, text):
    path = tmp_path / "sensitive"
    path.write_bytes(text)
    result = run_files(path)
    assert result.exit_code == 1 and not result.stdout
    assert result.stderr.startswith("error: ") and "sensitive" not in result.stderr


def test_identical_files_nonregular_and_large_inputs(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("key\nX\n")
    b.symlink_to(a)
    for paths in [(a, a), (a, b), (tmp_path,), (tmp_path / "missing",)]:
        run = run_files(*paths)
        assert run.exit_code == 1 and not run.stdout
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "fifo"
        os.mkfifo(fifo)
        assert run_files(fifo).exit_code == 1
    with a.open("wb") as file:
        file.truncate(8 * 1024 * 1024 + 1)
    assert run_files(a).exit_code == 1


def test_changed_during_check_is_not_returned(tmp_path, monkeypatch):
    a = tmp_path / "a"
    a.write_text("key\nX\n")
    original = _inspect_csv._profile

    def change_file(data):
        a.write_text("key\nY\n")
        return original(data)

    monkeypatch.setattr(_inspect_csv, "_profile", change_file)
    result = run_files(a)
    assert result.exit_code == 1 and not result.stdout and "changed" in result.stderr

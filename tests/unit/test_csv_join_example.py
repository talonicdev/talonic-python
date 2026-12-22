"""Public example contract, using invented exports and hand-counted expectations."""

import hashlib
import json
import sys

import pytest

from examples import review_csv_join as demo


def fixture(left, right, **changes):
    candidate = {
        "left": "Code",
        "right": "Réf",
        "inner_join_rows": 2,
        "unmatched_left": 0,
        "unmatched_right": 0,
        "extra_left_copies": 0,
        "extra_right_copies": 0,
        **changes,
    }
    return {
        "mode": "inspection",
        "sources": [hashlib.sha256(data).hexdigest() for data in (left, right)],
        "candidates": [candidate],
    }


def test_repeated_and_lost_records(capsys):
    left = b"Code,Units\nA,10\nB,4\n,20\nC,8\n"
    right = "Réf,State\nB,Open\nA,Closed\nA,Open\nD,Open\n".encode()
    report = fixture(
        left, right, inner_join_rows=3, unmatched_left=2, unmatched_right=1, extra_left_copies=1
    )
    assert demo.review(report, left, right) == 2
    assert capsys.readouterr().out.splitlines() == [
        "Pair 1 · 3 joined rows",
        "First file · 1 repeated · records 1",
        "First file · 2 unmatched · records 3, 4",
        "Second file · 1 unmatched · records 4",
    ]


def test_reordered_keys_utf8_and_multiline(capsys):
    left = '\ufeffCode,Label\r\n"AZ,07","A\nB"\r\n\r\n点,X\r\n'.encode()
    right = 'Réf\n点\n"AZ,07"\n'.encode()
    assert demo.review(fixture(left, right), left, right) == 0
    assert "AZ" not in capsys.readouterr().out


def test_explicit_pair_required_when_multiple_possible(capsys):
    left = b"Code\n001\n002\n"
    right = "Réf\n002\n001\n".encode()
    report = fixture(left, right)
    report["candidates"].insert(0, {"left": "unavailable"})
    assert demo.review(report, left, right) == 2
    assert "--pair" in capsys.readouterr().out
    assert demo.review(report, left, right, 2) == 0
    with pytest.raises(ValueError):
        demo.review(report, left, right, 0)
    report["candidates"] = []
    assert demo.review(report, left, right) == 2


def test_both_sides_repeat_and_blanks_do_not_pair():
    left = b"Code,val\n0001,12\n0001,9\n ,4\n"
    right = "Réf,val\n0001,30\n0001,21\n ,2\n".encode()
    report = fixture(
        left,
        right,
        inner_join_rows=4,
        unmatched_left=1,
        unmatched_right=1,
        extra_left_copies=2,
        extra_right_copies=2,
    )
    assert demo.review(report, left, right) == 2
    for name in ["inner_join_rows", "extra_left_copies", "unmatched_right"]:
        with pytest.raises(ValueError):
            demo.review(fixture(left, right, **{name: 0}), left, right)


@pytest.mark.parametrize(
    "reason", ["changed", "reversed", "malformed", "bad_width", "wrong_counts"]
)
def test_failed_checks_reveal_no_values(tmp_path, monkeypatch, capsys, reason):
    a = b"Code\nconfidential1\nconfidential2\n"
    b = "Réf\nconfidential2\nconfidential1\n".encode()
    if reason == "bad_width":
        a += b"extra,column\n"
    report = fixture(a, b)
    if reason == "changed":
        a += b"\n"
    if reason == "reversed":
        a, b = b, a
    if reason == "wrong_counts":
        report["candidates"][0]["unmatched_left"] = True
    payload = b"invalid" if reason == "malformed" else json.dumps(report).encode()
    paths = [tmp_path / name for name in ["join-check.json", "a.csv", "b.csv"]]
    for path, data in zip(paths, [payload, a, b], strict=True):
        path.write_bytes(data)
    monkeypatch.setattr(sys, "argv", ["review_csv_join.py", *map(str, paths)])
    assert demo.main() == 1
    out = capsys.readouterr()
    assert out.err and "confidential" not in out.err and not out.out

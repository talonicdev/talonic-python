"""Inspect one or two local CSVs without credentials, network requests or a supplied schema."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import stat
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_FILE_LIMIT = 8 * 1024 * 1024
_RECORD_LIMIT = 2_000
_EXAMPLES = 5
_PAIRS = 20
_NOTE = (
    "Inner join on exact nonblank text, with one-based record numbers after the header. "
    "Cardinality describes matched rows only, from left to right. Unmatched counts include blanks. "
    "Extra copies count joined rows beyond the matched input rows on that side. "
    "Overlap alone cannot establish what a row means. Check the relationship and units before "
    "adding any values. Headers are untrusted data."
)


class InspectionError(Exception):
    """Only fixed messages may cross the command line boundary."""


@dataclass
class _Column:
    name: str
    values: list[str]
    counts: Counter[str]
    summary: dict[str, object]


def _column(name: str, values: list[str]) -> _Column:
    first: dict[str, int] = {}
    counts: Counter[str] = Counter()
    blanks: list[int] = []
    repeated: list[list[int]] = []
    missing = 0
    for number, value in enumerate(values, 1):
        if not value.strip():
            missing += 1
            if len(blanks) < _EXAMPLES:
                blanks.append(number)
            continue
        if value in first and len(repeated) < _EXAMPLES:
            repeated.append([first[value], number])
        first.setdefault(value, number)
        counts[value] += 1
    return _Column(
        name,
        values,
        counts,
        {
            "name": name,
            "distinct": len(counts),
            "missing": missing,
            "duplicate_extras": len(values) - missing - len(counts),
            "first_blank_records": blanks,
            "first_repeated_records": [pair[1] for pair in repeated],
            "first_duplicate_pairs": repeated,
            "complete_unique": bool(values) and len(values) == len(counts),
        },
    )


def _read(path: Path) -> tuple[tuple[int, int], bytes]:
    try:
        # Never wait on a pipe or resolve a URL. Check the open descriptor as well.
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_size > _FILE_LIMIT:
            raise OSError
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
                raise OSError
            data = stream.read(_FILE_LIMIT + 1)
            if len(data) != opened.st_size or len(data) > _FILE_LIMIT:
                raise OSError
        return (opened.st_dev, opened.st_ino), data
    except (OSError, ValueError):
        raise InspectionError("Use a regular local file of at most 8 MiB per export.") from None


def _profile(raw: bytes) -> list[_Column]:
    try:
        text = raw.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError
        # Even in strict mode csv.reader accepts a double quote in an unquoted
        # field. The browser and MCP checks reject it. Doubled quotes in a quoted
        # field toggle twice. The CSV parser checks the closing delimiter.
        if '"' in text:
            quoted = False
            for index, char in enumerate(text):
                if char == '"':
                    if not quoted and index and text[index - 1] not in ',\r\n"':
                        raise ValueError
                    quoted = not quoted
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = next((row for row in reader if row), [])
        if (
            not 1 <= len(header) <= 64
            or len(set(header)) != len(header)
            or any(not name.strip() or len(name) > 256 for name in header)
        ):
            raise InspectionError("Use 1 to 64 distinct nonblank headers of up to 256 characters.")
        data: list[list[str]] = []
        for record in reader:
            if not record:
                continue
            if len(record) != len(header):
                raise ValueError
            if len(data) == _RECORD_LIMIT:
                raise InspectionError("Use at most 2,000 records per export. No partial report.")
            data.append(record)
        return [_column(key, [row[i] for row in data]) for i, key in enumerate(header)]
    except (ValueError, csv.Error):
        raise InspectionError("Use valid, equal-width, comma-separated UTF-8 records.") from None


def _pair(left: _Column, right: _Column) -> dict[str, Any] | None:
    shared = left.counts.keys() & right.counts.keys()
    if not shared:
        return None
    joined = sum(left.counts[key] * right.counts[key] for key in shared)
    matched_left = sum(left.counts[key] for key in shared)
    matched_right = sum(right.counts[key] for key in shared)
    source = "many" if joined > matched_right else "one"
    target = "many" if joined > matched_left else "one"
    return {
        "left": left.name,
        "right": right.name,
        "shared_distinct": len(shared),
        "inner_join_rows": joined,
        "matched_cardinality": f"{source}_to_{target}",
        "unmatched_left": len(left.values) - matched_left,
        "unmatched_right": len(right.values) - matched_right,
        "extra_left_copies": joined - matched_left,
        "extra_right_copies": joined - matched_right,
        "repeats_left_rows": joined > matched_left,
        "repeats_right_rows": joined > matched_right,
        "complete_one_to_one": len(shared) == len(left.values) == len(right.values),
    }


def _examples(pair: dict[str, Any], side: str, col: _Column, other: _Column) -> None:
    missing: list[int] = []
    multiplied: list[dict[str, int]] = []
    for record, value in enumerate(col.values, 1):
        matches = other.counts[value]
        if not matches and len(missing) < _EXAMPLES:
            missing.append(record)
        if matches > 1 and len(multiplied) < _EXAMPLES:
            multiplied.append({"record": record, "copies": matches})
    pair[f"first_unmatched_{side}"] = missing
    pair[f"first_multiplied_{side}"] = multiplied


def _joins(a: list[_Column], b: list[_Column]) -> dict[str, object]:
    pairs = [p for left in a for right in b if (p := _pair(left, right))]
    pairs.sort(
        key=lambda p: (
            not p["complete_one_to_one"],
            -p["shared_distinct"],
            p["unmatched_left"] + p["unmatched_right"],
        )
    )
    left_by_name = {col.name: col for col in a}
    right_by_name = {col.name: col for col in b}
    for pair in pairs[:_PAIRS]:
        x, y = left_by_name[pair["left"]], right_by_name[pair["right"]]
        _examples(pair, "left", x, y)
        _examples(pair, "right", y, x)
    return {
        "overlapping_pairs": len(pairs),
        "one_to_one_pairs": sum(p["complete_one_to_one"] for p in pairs),
        "candidates": pairs[:_PAIRS],
        "truncated": len(pairs) > _PAIRS,
    }


def inspect_csv(first: Path, second: Path | None) -> dict[str, object]:
    """Produce the inspection report consumed by the standalone Python verifier."""
    paths = [first] if second is None else [first, second]
    files = [_read(path) for path in paths]
    if len(files) == 2 and files[0][0] == files[1][0]:
        raise InspectionError("Use two distinct files.")
    tables = [_profile(raw) for _, raw in files]
    report: dict[str, object] = {
        "mode": "inspection",
        "sources": [hashlib.sha256(raw).hexdigest() for _, raw in files],
    }
    for side, columns in zip(("left", "right"), tables, strict=False):
        report[side] = {
            "records": len(columns[0].values),
            "columns": [c.summary for c in columns],
        }
    if len(tables) == 2:
        report.update(_joins(*tables))
    report["interpretation"] = _NOTE
    # Hold the report until both local copies are still the ones we inspected.
    for path, earlier in zip(paths, files, strict=True):
        if _read(path) != earlier:
            raise InspectionError("An export changed. Retry with current copies.")
    return report

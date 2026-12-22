"""Recheck one proposed CSV join locally with Python 3.10+ and the standard library.

Run: python review_csv_join.py join-check.json shipments.csv updates.csv
Save the report in the Talonic CSV join checker. Use two trusted local CSVs in
the original order. This example reads no paths from the report and prints no
cell values. Check that the selected columns refer to the same thing yourself.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

LIMIT = 8 * 1024 * 1024


def read_local(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError
    with path.open("rb") as source:
        data = source.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError
    return data


def keys(data: bytes, field: str) -> list[str]:
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = next((row for row in rows if row), [])
    if not 1 <= len(header) <= 64 or len(set(header)) != len(header):
        raise ValueError
    position = header.index(field)
    values: list[str] = []
    for row in rows:
        if not row:
            continue
        if len(values) >= 2_000 or len(row) != len(header):
            raise ValueError
        values.append(row[position])
    return values


def copies(values: list[str], other: list[str]) -> list[int]:
    counts = Counter(key for key in other if key.strip())
    return [counts[key] for key in values]


def review(report: dict[str, Any], left: bytes, right: bytes, pair: int | None = None) -> int:
    if report["mode"] != "inspection":
        raise ValueError
    if report["sources"] != [hashlib.sha256(data).hexdigest() for data in (left, right)]:
        print("Files changed or in a different order. Save a new report.", file=sys.stderr)
        return 1
    choices = report["candidates"]
    if not isinstance(choices, list) or len(choices) > 20:
        raise ValueError
    if not choices:
        print("No candidate to check. Review the files and their coverage.")
        return 2
    if pair is None and len(choices) > 1:
        print(f"Review the {len(choices)} listed pairs and choose one with --pair NUMBER.")
        return 2
    number = 1 if pair is None else pair
    if not 1 <= number <= len(choices):
        raise ValueError
    selected = choices[number - 1]
    a = keys(left, selected["left"])
    b = keys(right, selected["right"])
    first, second = copies(a, b), copies(b, a)
    joined = sum(first)
    if not joined:
        raise ValueError
    checks = {"inner_join_rows": joined}
    for side, matches in [("left", first), ("right", second)]:
        missing = matches.count(0)
        checks[f"unmatched_{side}"] = missing
        checks[f"extra_{side}_copies"] = joined - (len(matches) - missing)
    if any(type(selected[k]) is not int or selected[k] != value for k, value in checks.items()):
        raise ValueError
    print(f"Pair {number} · {joined} joined rows")
    for label, matches in [("First", first), ("Second", second)]:
        for issue, indexes in [
            ("repeated", [i for i, n in enumerate(matches, 1) if n > 1]),
            ("unmatched", [i for i, n in enumerate(matches, 1) if n == 0]),
        ]:
            if indexes:
                sample = ", ".join(map(str, indexes[:5]))
                print(f"{label} file · {len(indexes)} {issue} · records {sample}")
    if left == right:
        print("The files have identical contents. Confirm they are independent.")
        return 2
    if any(n != 1 for n in first + second):
        return 2
    print("All supplied records match once. Confirm key meaning, coverage and units.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--pair", type=int, help="Position in the saved candidate list, from 1")
    args = parser.parse_args()
    try:
        report = json.loads(read_local(args.report).decode("utf-8"))
        return review(report, read_local(args.first), read_local(args.second), args.pair)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, csv.Error):
        print("Cannot verify this pair. Check the report and both original CSVs.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

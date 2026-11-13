"""Shared resource helpers."""

from __future__ import annotations

from typing import Any


def compact(**values: Any) -> dict[str, Any]:  # noqa: ANN401
    """Return the keyword arguments that are not None, in call order.

    Used for query strings and JSON bodies, where an omitted optional must not
    be sent at all.
    """
    return {key: value for key, value in values.items() if value is not None}

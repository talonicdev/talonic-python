"""Decode a multipart/form-data request the way the API's upload parser would."""

from __future__ import annotations

from email.parser import BytesParser
from email.policy import HTTP
from typing import NamedTuple

import httpx


class Part(NamedTuple):
    filename: str | None
    content_type: str | None
    content: bytes

    @property
    def text(self) -> str:
        return self.content.decode()


def parse_multipart(request: httpx.Request) -> dict[str, Part]:
    content_type = request.headers["content-type"]
    assert content_type.startswith("multipart/form-data"), content_type
    raw = b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + request.read()
    message = BytesParser(policy=HTTP).parsebytes(raw)
    parts: dict[str, Part] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        assert isinstance(name, str)
        parts[name] = Part(
            filename=part.get_filename(),
            content_type=part.get("content-type"),
            content=part.get_payload(decode=True),
        )
    return parts

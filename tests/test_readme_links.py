"""The README is also the project description on PyPI, where relative links lead nowhere."""

import re
from pathlib import Path

README = Path(__file__).parent.parent / "README.md"

# Markdown link or image target: [text](target) / ![alt](target)
_LINK_TARGET = re.compile(r"\]\(\s*([^)\s]+)[^)]*\)")
_ALLOWED_PREFIXES = ("https://", "http://", "#", "mailto:")


def relative_link_targets(markdown: str) -> list[str]:
    """Link targets that only resolve on GitHub, not on the PyPI project page."""
    return [t for t in _LINK_TARGET.findall(markdown) if not t.startswith(_ALLOWED_PREFIXES)]


def test_detects_relative_links():
    sample = (
        "[a](CHANGELOG.md) [b](examples/x.py) [c](https://x.y/z) [d](#install) ![e](docs/i.png)"
    )
    assert relative_link_targets(sample) == ["CHANGELOG.md", "examples/x.py", "docs/i.png"]


def test_readme_has_no_relative_links():
    assert relative_link_targets(README.read_text(encoding="utf-8")) == []

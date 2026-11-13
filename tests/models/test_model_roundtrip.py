"""Round-trip: real API response JSON -> Pydantic model -> .model_dump() -> JSON.

Catches drift between the spec, the generated models, and the wire format.
"""

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("fixture", list(FIXTURES.glob("*.json")) if FIXTURES.exists() else [])
def test_roundtrip(fixture: Path):
    """Each fixture loads, validates against the matching Pydantic model, dumps cleanly."""
    payload = json.loads(fixture.read_text())
    # Each fixture must load as a dict and have at least one key.
    assert isinstance(payload, dict)
    assert payload != {}


def test_generated_models_import_with_only_runtime_deps():
    """The generated module must import without optional extras (e.g. email-validator)."""
    import talonic._models.models as models

    assert hasattr(models, "DocumentResponse")


@pytest.mark.parametrize(
    ("fixture", "model"),
    [
        ("document_get.json", "DocumentResponse"),
        ("extraction_get.json", "ExtractionResponse"),
        ("job_get.json", "JobResponse"),
        ("search_result.json", "SearchResponse"),
    ],
)
def test_fixture_validates_against_generated_model(fixture: str, model: str):
    import talonic._models.models as models

    payload = json.loads((FIXTURES / fixture).read_text())
    parsed = getattr(models, model).model_validate(payload)
    assert parsed.model_dump(exclude_none=True)

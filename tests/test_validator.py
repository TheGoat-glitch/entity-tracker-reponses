"""Tests for entity validation."""

from unittest.mock import MagicMock

from src.models import AppConfig
from src.validator import EntityValidator


def test_validate_until_stable_adds_missing() -> None:
    config = AppConfig(num_workers=1)
    llm = MagicMock()
    llm.generate_json.side_effect = [
        {"entities": ["REI"]},
        {"entities": []},
    ]
    validator = EntityValidator(config, llm)

    responses = ["Shop at REI for gear"]
    entities = validator.validate_until_stable(responses, ["Nike", "Amazon"])

    assert "REI" in entities
    assert "Nike" in entities
    assert llm.generate_json.call_count == 2


def test_validate_until_stable_no_changes() -> None:
    config = AppConfig(num_workers=1)
    llm = MagicMock()
    llm.generate_json.return_value = {"entities": []}
    validator = EntityValidator(config, llm)

    entities = validator.validate_until_stable(["Nike shoes"], ["Nike"])
    assert entities == ["Nike"]
    llm.generate_json.assert_called_once()

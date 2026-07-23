"""Tests for entity extraction utilities."""

from unittest.mock import MagicMock

import pytest

from src.cache import ExtractionCache
from src.extractor import EntityExtractor
from src.models import AppConfig
from src.utils import hash_text, normalize_entity_name, parse_json_object


def test_hash_text_stable() -> None:
    assert hash_text("hello") == hash_text("hello")
    assert hash_text(" hello ") == hash_text("hello")
    assert hash_text("hello") != hash_text("world")


def test_normalize_entity_name() -> None:
    assert normalize_entity_name("  Nike  ") == "Nike"
    assert normalize_entity_name("REI   Co") == "REI Co"


def test_parse_json_object_strips_markdown() -> None:
    raw = '```json\n{"entities":["Nike","Amazon"]}\n```'
    parsed = parse_json_object(raw)
    assert parsed["entities"] == ["Nike", "Amazon"]


def test_parse_json_object_embedded() -> None:
    raw = 'Here is data {"entities":["REI"]} end'
    parsed = parse_json_object(raw)
    assert parsed["entities"] == ["REI"]


def test_parse_json_object_invalid() -> None:
    with pytest.raises(ValueError):
        parse_json_object("not json")


def test_extractor_uses_cache(tmp_path) -> None:
    config = AppConfig(cache_folder=tmp_path / "cache")
    cache = ExtractionCache(config.cache_folder)
    llm = MagicMock()
    llm.generate_json.return_value = {"entities": ["Nike", "Amazon"]}

    extractor = EntityExtractor(config, cache, llm)
    text = "Buy Nike on Amazon"

    first = extractor.extract_single(text)
    second = extractor.extract_single(text)

    assert first.entities == ["Nike", "Amazon"]
    assert second.from_cache is True
    llm.generate_json.assert_called_once()


def test_clean_entities_deduplicates() -> None:
    result = EntityExtractor._clean_entities(["Nike", "nike", " Amazon ", 123, ""])
    assert result == ["Nike", "Amazon"]

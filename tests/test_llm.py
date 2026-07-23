"""Tests for LLM JSON parsing and Ollama client."""

import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from src.llm import OllamaClient


def test_generate_json_retries_on_malformed() -> None:
    client = OllamaClient(max_retries=3)
    with patch.object(client, "generate", side_effect=["not json", '{"entities":[]}']) as mock_gen:
        result = client.generate_json("prompt")
        assert result == {"entities": []}
        assert mock_gen.call_count == 2


def test_generate_json_raises_after_max_retries() -> None:
    client = OllamaClient(max_retries=2)
    with patch.object(client, "generate", return_value="bad"):
        with pytest.raises(ValueError, match="Failed to obtain valid JSON"):
            client.generate_json("prompt")


@patch("src.llm.requests.post")
def test_generate_calls_ollama(mock_post: MagicMock) -> None:
    mock_post.return_value = MagicMock(
        status_code=200,
        json=lambda: {"response": '{"entities":["Nike"]}'},
    )
    mock_post.return_value.raise_for_status = MagicMock()

    client = OllamaClient(model="qwen3:8b")
    raw = client.generate("test prompt")
    assert "Nike" in raw
    mock_post.assert_called_once()


@patch("src.llm.requests.get")
def test_is_available(mock_get: MagicMock) -> None:
    mock_get.return_value = MagicMock(status_code=200)
    assert OllamaClient().is_available() is True

    mock_get.side_effect = requests.RequestException("down")
    assert OllamaClient().is_available() is False

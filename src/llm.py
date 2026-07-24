"""Ollama LLM client for local entity extraction."""

from __future__ import annotations

import json
from pathlib import Path

import time

import requests

from src.logger import get_logger
from src.utils import parse_json_object

logger = get_logger("llm")


class OllamaClient:
    """Client for interacting with a local Ollama server."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:3b",
        temperature: float = 0.0,
        max_retries: int = 3,
        timeout: int = 120,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_retries = max_retries
        self.timeout = timeout


    def generate(self, prompt: str) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": self.temperature},
        }

        logger.info("Sending request to Ollama (%d characters)", len(prompt))
        start = time.perf_counter()

        logger.info("Sending request (%d chars)", len(prompt))
        response = requests.post(
            url,
            json=payload,
            timeout=self.timeout,
        )
        logger.info("HTTP returned")

        logger.info(
            "HTTP response received in %.2f seconds",
            time.perf_counter() - start,
        )

        response.raise_for_status()

        data = response.json()

        logger.info("Finished parsing HTTP response")

        return data["response"]

    def generate_json(self, prompt: str) -> dict:
        """Generate and parse a JSON object, retrying on malformed output."""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                raw = self.generate(prompt)
                return parse_json_object(raw)
            except (ValueError, json.JSONDecodeError) as exc:
                last_error = exc
                logger.warning(
                    "Malformed JSON from Ollama (attempt %d/%d): %s",
                    attempt,
                    self.max_retries,
                    exc,
                )
        raise ValueError(
            f"Failed to obtain valid JSON after {self.max_retries} attempts"
        ) from last_error

    def is_available(self) -> bool:
        """Check whether the Ollama server is reachable."""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return response.status_code == 200
        except requests.RequestException:
            return False


def load_prompt_template(path: Path) -> str:
    """Load a prompt template from disk."""
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def render_prompt(template: str, **values: str) -> str:
    """Render a prompt template using simple placeholder replacement."""
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace(f"{{{key}}}", value)
    return rendered

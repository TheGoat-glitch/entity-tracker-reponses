"""Shared utility functions."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


def hash_text(text: str) -> str:
    """Return a stable SHA-256 hash for the given text."""
    normalized = text.strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def normalize_entity_name(name: str) -> str:
    """Normalize an entity name for comparison and deduplication."""
    cleaned = name.strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def unique_preserve_order(items: list[str]) -> list[str]:
    """Return unique items preserving first-seen order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def parse_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from raw LLM output.

    Strips markdown fences and surrounding whitespace before parsing.

    Args:
        raw: Raw model output expected to contain a JSON object.

    Returns:
        Parsed dictionary.

    Raises:
        ValueError: If the content cannot be parsed as a JSON object.
    """
    text = raw.strip()
    if not text:
        raise ValueError("Empty LLM response")

    # Remove optional markdown code fences.
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    # Extract the first JSON object if extra prose is present.
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in LLM response")

    candidate = text[start : end + 1]
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object")
    return parsed


def strip_ui_artifacts(text: str) -> str:
    """Remove common UI/hyperlink artifacts while preserving readable text."""
    cleaned = text
    # Markdown links: [label](url) -> label
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    # HTML anchors: <a ...>text</a> -> text
    cleaned = re.sub(r"<a[^>]*>(.*?)</a>", r"\1", cleaned, flags=re.IGNORECASE | re.DOTALL)
    # Bare URLs
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    return cleaned


def split_sentences(text: str) -> list[str]:
    """Split text into sentence-like segments."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()]


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Return start/end spans for sentence-like segments."""
    spans: list[tuple[int, int]] = []
    for match in re.finditer(r"[^\n.!?]+(?:[.!?](?:\s|$)|$)|[^\n]+", text):
        start, end = match.span()
        segment = text[start:end].strip()
        if segment:
            spans.append((start, end))
    if not spans and text.strip():
        spans.append((0, len(text)))
    return spans


def save_json(path: Path, data: dict[str, Any]) -> None:
    """Write a dictionary to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path: Path) -> dict[str, Any] | None:
    """Load a JSON file if it exists."""
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None

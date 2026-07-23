"""Disk-backed cache for LLM entity extractions."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from src.logger import get_logger
from src.utils import hash_text

logger = get_logger("cache")


class ExtractionCache:
    """Persistent hash-based cache for entity extraction results."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._index_path = self.cache_dir / "index.json"
        self._index: dict[str, list[str]] = self._load_index()

    def _load_index(self) -> dict[str, list[str]]:
        if not self._index_path.exists():
            return {}
        try:
            with self._index_path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                return {key: list(value) for key, value in data.items()}
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not load cache index: %s", exc)
        return {}

    def _save_index(self) -> None:
        with self._index_path.open("w", encoding="utf-8") as handle:
            json.dump(self._index, handle, indent=2, ensure_ascii=False)

    def get(self, response_text: str) -> list[str] | None:
        """Return cached entities for a response, if present."""
        key = hash_text(response_text)
        with self._lock:
            return self._index.get(key)

    def set(self, response_text: str, entities: list[str]) -> None:
        """Store entities for a response text."""
        key = hash_text(response_text)
        with self._lock:
            self._index[key] = list(entities)
            self._save_index()

    def contains(self, response_text: str) -> bool:
        """Return True if the response text is cached."""
        key = hash_text(response_text)
        with self._lock:
            return key in self._index

    def size(self) -> int:
        """Return number of cached entries."""
        with self._lock:
            return len(self._index)

    def export_snapshot(self, path: Path) -> None:
        """Write a snapshot of the cache index to disk."""
        with self._lock:
            payload: dict[str, Any] = {"entries": self._index}
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)

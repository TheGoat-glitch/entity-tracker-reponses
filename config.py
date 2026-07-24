"""Application configuration loading."""

from __future__ import annotations

import os
from pathlib import Path

from src.models import AppConfig


def _env_path(key: str, default: Path) -> Path:
    value = os.getenv(key)
    return Path(value) if value else default


def _env_int(key: str, default: int) -> int:
    value = os.getenv(key)
    if value is None:
        return default
    return int(value)


def _env_float(key: str, default: float) -> float:
    value = os.getenv(key)
    if value is None:
        return default
    return float(value)


def _env_bool(key: str, default: bool) -> bool:
    value = os.getenv(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_config(base_dir: Path | None = None) -> AppConfig:
    """Load configuration from environment variables with sensible defaults.

    Environment variables:
        ET_INPUT_FOLDER, ET_OUTPUT_FOLDER, ET_CACHE_FOLDER,
        ET_CHECKPOINT_FOLDER, ET_MODEL, ET_OLLAMA_BASE_URL,
        ET_MASTER_DICTIONARY_PATH, ET_DICTIONARY_FOLDER,
        ET_TEMPERATURE, ET_MAX_RETRIES, ET_NUM_WORKERS,
        ET_REQUEST_TIMEOUT, ET_ENABLE_CHECKPOINTING, ET_LOG_LEVEL

    Args:
        base_dir: Optional project root for resolving relative paths.

    Returns:
        Populated AppConfig instance.
    """
    root = base_dir or Path.cwd()

    config = AppConfig(
        input_folder=_env_path("ET_INPUT_FOLDER", root / "input"),
        output_folder=_env_path("ET_OUTPUT_FOLDER", root / "output"),
        cache_folder=_env_path("ET_CACHE_FOLDER", root / ".cache"),
        checkpoint_folder=_env_path("ET_CHECKPOINT_FOLDER", root / ".checkpoints"),
        master_dictionary_path=_env_path(
            "ET_MASTER_DICTIONARY_PATH", root / "master_dictionary.json"
        ),
        dictionary_folder=_env_path("ET_DICTIONARY_FOLDER", root / "dictionaries"),
        model=os.getenv("ET_MODEL", "qwen2.5:3b"),
        ollama_base_url=os.getenv("ET_OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=_env_float("ET_TEMPERATURE", 0.0),
        max_retries=_env_int("ET_MAX_RETRIES", 3),
        num_workers=_env_int("ET_NUM_WORKERS", 4),
        request_timeout=_env_int("ET_REQUEST_TIMEOUT", 120),
        extraction_prompt_path=root / "prompts" / "extraction_prompt.txt",
        validation_prompt_path=root / "prompts" / "validation_prompt.txt",
        enable_checkpointing=_env_bool("ET_ENABLE_CHECKPOINTING", True),
        log_level=os.getenv("ET_LOG_LEVEL", "INFO"),
    )
    config.ensure_directories()
    return config

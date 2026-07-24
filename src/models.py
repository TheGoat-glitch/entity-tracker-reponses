"""Data models for the entity tracker application."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class EntityType(str, Enum):
    """Classification of a commercial entity."""

    BRAND = "brand"
    RETAILER = "retailer"
    COMPANY = "company"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class CSVRow:
    """A single row parsed from an input CSV file."""

    row_index: int
    prompt: str
    response: str
    source_file: str


@dataclass
class ExtractionResult:
    """Result of LLM entity extraction for a single response."""

    response_hash: str
    entities: list[str]
    from_cache: bool = False


@dataclass
class EntityOccurrence:
    """A single entity occurrence within response text."""

    entity: str
    start: int
    end: int
    sentence_index: int


@dataclass
class TrackingRow:
    """Tracking data for one CSV row."""

    row_index: int
    prompt: str
    response: str
    entity_presence: dict[str, bool]
    ordered_positions: list[str]


@dataclass
class WorkbookData:
    """Complete data required to write an Excel workbook."""

    source_csv: Path
    entities: list[str]
    tracking_rows: list[TrackingRow]
    entity_totals: dict[str, int]


@dataclass
class CheckpointState:
    """Persisted checkpoint for resume-after-interruption."""

    csv_path: str
    entity_dictionary: list[str]
    processed_row_indices: list[int]
    validation_pass: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize checkpoint to a JSON-compatible dictionary."""
        return {
            "csv_path": self.csv_path,
            "entity_dictionary": self.entity_dictionary,
            "processed_row_indices": self.processed_row_indices,
            "validation_pass": self.validation_pass,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CheckpointState:
        """Deserialize checkpoint from a dictionary."""
        return cls(
            csv_path=data["csv_path"],
            entity_dictionary=list(data.get("entity_dictionary", [])),
            processed_row_indices=list(data.get("processed_row_indices", [])),
            validation_pass=int(data.get("validation_pass", 0)),
        )


@dataclass
class AppConfig:
    """Application configuration."""

    input_folder: Path = field(default_factory=lambda: Path("input"))
    output_folder: Path = field(default_factory=lambda: Path("output"))
    cache_folder: Path = field(default_factory=lambda: Path(".cache"))
    checkpoint_folder: Path = field(default_factory=lambda: Path(".checkpoints"))
    master_dictionary_path: Path = field(
        default_factory=lambda: Path("master_dictionary.json")
    )
    dictionary_folder: Path = field(default_factory=lambda: Path("dictionaries"))

    model: str = "qwen2.5:3b"
    ollama_base_url: str = "http://localhost:11434"
    temperature: float = 0.0
    max_retries: int = 3
    num_workers: int = 4
    request_timeout: int = 120

    extraction_prompt_path: Path = field(
        default_factory=lambda: Path("prompts/extraction_prompt.txt")
    )
    validation_prompt_path: Path = field(
        default_factory=lambda: Path("prompts/validation_prompt.txt")
    )

    enable_checkpointing: bool = True
    update_dictionary: bool = False
    log_level: str = "INFO"

    def ensure_directories(self) -> None:
        """Create required directories if they do not exist."""
        for folder in (
            self.input_folder,
            self.output_folder,
            self.cache_folder,
            self.checkpoint_folder,
            self.dictionary_folder,
        ):
            folder.mkdir(parents=True, exist_ok=True)

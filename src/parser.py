"""CSV parsing for LLM prompt/response files."""

from __future__ import annotations

import csv
from pathlib import Path

from src.logger import get_logger
from src.models import CSVRow

logger = get_logger("parser")

PROMPT_ALIASES = ("prompt", "prompts", "question", "query", "input")
RESPONSE_ALIASES = ("response", "responses", "answer", "output", "completion", "reply")


class CSVParser:
    """Parse CSV files containing Prompt and Response columns."""

    def __init__(self, encoding: str = "utf-8-sig") -> None:
        self.encoding = encoding

    def parse_file(self, csv_path: Path) -> list[CSVRow]:
        """Read and parse a CSV file.

        Supports UTF-8, quoted fields, and multiline cell values.

        Args:
            csv_path: Path to the CSV file.

        Returns:
            List of CSVRow objects.

        Raises:
            ValueError: If required columns cannot be detected.
            FileNotFoundError: If the CSV file does not exist.
        """
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")

        logger.info("Reading CSV: %s", csv_path.name)

        with csv_path.open("r", encoding=self.encoding, newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"No header row found in {csv_path}")

            prompt_col = self._detect_column(reader.fieldnames, PROMPT_ALIASES)
            response_col = self._detect_column(reader.fieldnames, RESPONSE_ALIASES)

            if prompt_col is None:
                raise ValueError(
                    f"Could not detect Prompt column in {csv_path.name}. "
                    f"Headers: {reader.fieldnames}"
                )
            if response_col is None:
                raise ValueError(
                    f"Could not detect Response column in {csv_path.name}. "
                    f"Headers: {reader.fieldnames}"
                )

            rows: list[CSVRow] = []
            for index, record in enumerate(reader, start=1):
                prompt = (record.get(prompt_col) or "").strip()
                response = (record.get(response_col) or "").strip()
                if not prompt and not response:
                    continue
                rows.append(
                    CSVRow(
                        row_index=index,
                        prompt=prompt,
                        response=response,
                        source_file=csv_path.name,
                    )
                )

        logger.info("Parsed %d rows from %s", len(rows), csv_path.name)
        return rows

    def parse_folder(self, folder: Path) -> dict[Path, list[CSVRow]]:
        """Parse all CSV files in a folder.

        Args:
            folder: Directory containing CSV files.

        Returns:
            Mapping of file path to parsed rows.
        """
        if not folder.exists():
            raise FileNotFoundError(f"Input folder not found: {folder}")

        csv_files = sorted(folder.glob("*.csv"))
        if not csv_files:
            logger.warning("No CSV files found in %s", folder)
            return {}

        results: dict[Path, list[CSVRow]] = {}
        for csv_path in csv_files:
            results[csv_path] = self.parse_file(csv_path)
        return results

    @staticmethod
    def _detect_column(fieldnames: list[str], aliases: tuple[str, ...]) -> str | None:
        """Detect a column name using case-insensitive alias matching."""
        normalized = {name.strip().casefold(): name for name in fieldnames}
        for alias in aliases:
            if alias in normalized:
                return normalized[alias]
        return None

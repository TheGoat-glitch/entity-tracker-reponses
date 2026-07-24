#!/usr/bin/env python3
"""Entry point for the entity tracker application."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openpyxl import Workbook

from config import load_config
from src.cache import ExtractionCache
from src.excel_writer import ExcelWriter
from src.extractor import EntityExtractor
from src.llm import OllamaClient
from src.logger import setup_logging, get_logger
from src.models import AppConfig, CheckpointState, CSVRow, WorkbookData
from src.parser import CSVParser
from src.tracker import EntityTracker
from src.utils import load_json, save_json
from src.validator import EntityValidator

logger = get_logger("run_tracker")


class EntityTrackerApp:
    """End-to-end application for CSV processing and Excel workbook generation."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.master_dictionary = self._load_master_dictionary()
        self.parser = CSVParser()
        self.cache = ExtractionCache(config.cache_folder)
        self.llm = OllamaClient(
            base_url=config.ollama_base_url,
            model=config.model,
            temperature=config.temperature,
            max_retries=config.max_retries,
            timeout=config.request_timeout,
        )
        self.extractor = EntityExtractor(config, self.cache, self.llm)
        self.validator = EntityValidator(config, self.llm)
        self.excel_writer = ExcelWriter()

    def run(self) -> list[Path]:
        """Process all CSV files in the input folder."""
        if self.config.update_dictionary and not self.llm.is_available():
            raise ConnectionError(
                f"Ollama is not reachable at {self.config.ollama_base_url}. "
                "Ensure Ollama is running and the model is downloaded."
            )

        parsed_files = self.parser.parse_folder(self.config.input_folder)
        if not parsed_files:
            logger.warning("No CSV files to process.")
            return []

        output_paths: list[Path] = []
        for csv_path, rows in parsed_files.items():
            output_paths.append(self.process_csv(csv_path, rows))

        logger.info("Done.")
        return output_paths

    def process_csv(self, csv_path: Path, rows: list[CSVRow] | None = None) -> Path:
        """Process one CSV file and write a tracked Excel workbook."""
        if rows is None:
            rows = self.parser.parse_file(csv_path)

        responses = [row.response for row in rows if row.response.strip()]
        checkpoint = self._load_checkpoint(csv_path) if self.config.enable_checkpointing else None

        if checkpoint and checkpoint.entity_dictionary:
            logger.info("Resuming from checkpoint for %s", csv_path.name)
            entities = checkpoint.entity_dictionary
            if self.config.update_dictionary:
                self.master_dictionary = list(entities)
        else:
            dictionary_path = self._dictionary_path(csv_path)
            if self.config.update_dictionary:
                self.master_dictionary = self._load_master_dictionary(dictionary_path)
                discovered = self.extractor.build_master_dictionary(responses)
                entities = EntityExtractor._clean_entities(
                    self.master_dictionary + discovered
                )
                entities = self.validator.validate_until_stable(responses, entities)
                self.master_dictionary = entities
            else:
                self.master_dictionary = self._load_master_dictionary(dictionary_path)
                if not self.master_dictionary:
                    raise FileNotFoundError(
                        f"Master dictionary not found or empty: "
                        f"{dictionary_path}. "
                        "Run with --update-dictionary to create it."
                    )
                entities = list(self.master_dictionary)
            self._save_checkpoint(
                csv_path,
                CheckpointState(
                    csv_path=str(csv_path),
                    entity_dictionary=entities,
                    processed_row_indices=[],
                ),
            )

        tracker = EntityTracker(entities)
        output_path = self.config.output_folder / f"{csv_path.stem}_tracked.xlsx"

        if (
            self.config.enable_checkpointing
            and checkpoint
            and checkpoint.processed_row_indices
        ):
            result = self._write_incremental(
                csv_path, rows, tracker, output_path, checkpoint
            )
            if self.config.update_dictionary:
                self._save_master_dictionary(self.master_dictionary, self._dictionary_path(csv_path))
            return result

        logger.info("Writing workbook...")
        workbook_data = tracker.build_workbook_data(csv_path, rows)
        result = self.excel_writer.write(workbook_data, output_path)
        self._clear_checkpoint(csv_path)
        if self.config.update_dictionary:
            self._save_master_dictionary(self.master_dictionary, self._dictionary_path(csv_path))
        return result

    def _dictionary_path(self, csv_path: Path) -> Path:
        """Return the dictionary for a company CSV, or the legacy path."""
        company = csv_path.name.split("_prompts_insights_", maxsplit=1)[0]
        if company in {
            "quadlockcase",
            "princesspolly",
            "minimalistgardener",
            "oneplanet",
            "sukinnaturals",
            "theshedluxe",
        }:
            return self.config.dictionary_folder / f"{company}.json"
        return self.config.master_dictionary_path

    def _load_master_dictionary(self, path: Path | None = None) -> list[str]:
        """Load the persistent dictionary, returning an empty list if absent."""
        dictionary_path = path or self.config.master_dictionary_path
        data = load_json(dictionary_path)
        if data is None:
            return []
        raw_entities = data.get("entities", [])
        if not isinstance(raw_entities, list):
            raise ValueError(
                f"Invalid master dictionary format: {dictionary_path}"
            )
        entities = EntityExtractor._clean_entities(raw_entities)
        logger.info(
            "Loaded %d entities from %s",
            len(entities),
            dictionary_path,
        )
        return entities

    def _save_master_dictionary(self, entities: list[str], path: Path | None = None) -> None:
        """Persist the current master dictionary."""
        dictionary_path = path or self.config.master_dictionary_path
        save_json(dictionary_path, {"entities": entities})
        logger.info(
            "Saved %d entities to %s",
            len(entities),
            dictionary_path,
        )

    def _write_incremental(
        self,
        csv_path: Path,
        rows: list[CSVRow],
        tracker: EntityTracker,
        output_path: Path,
        checkpoint: CheckpointState,
    ) -> Path:
        """Resume partial workbook generation from a checkpoint."""
        processed = set(checkpoint.processed_row_indices)
        all_tracking = tracker.build_tracking_rows(rows)
        tracking_by_index = {item.row_index: item for item in all_tracking}
        max_positions = max((len(item.ordered_positions) for item in all_tracking), default=1)

        wb = Workbook()
        ws = wb.active
        ws.title = "Entity Tracking"
        headers = ExcelWriter._build_headers(tracker.entities, max_positions)
        ws.append(headers)
        self.excel_writer._style_header_row(ws, len(headers))

        for row in rows:
            if row.row_index in processed:
                self.excel_writer.write_incremental_row(
                    ws,
                    tracking_by_index[row.row_index],
                    tracker.entities,
                    max_positions,
                )

        for row in rows:
            if row.row_index in processed:
                continue
            tracking_row = tracker.build_tracking_rows([row])[0]
            tracking_by_index[row.row_index] = tracking_row
            self.excel_writer.write_incremental_row(
                ws, tracking_row, tracker.entities, max_positions
            )
            processed.add(row.row_index)
            self._save_checkpoint(
                csv_path,
                CheckpointState(
                    csv_path=str(csv_path),
                    entity_dictionary=tracker.entities,
                    processed_row_indices=sorted(processed),
                ),
            )

        workbook_data = WorkbookData(
            source_csv=csv_path,
            entities=tracker.entities,
            tracking_rows=[tracking_by_index[r.row_index] for r in rows],
            entity_totals=tracker.compute_entity_totals(list(tracking_by_index.values())),
        )
        self.excel_writer._append_totals_row(ws, workbook_data, max_positions, len(headers))
        self.excel_writer._apply_sheet_formatting(ws, len(headers))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        logger.info("Workbook saved: %s", output_path)
        self._clear_checkpoint(csv_path)
        return output_path

    def _checkpoint_path(self, csv_path: Path) -> Path:
        safe_name = csv_path.stem.replace(" ", "_")
        return self.config.checkpoint_folder / f"{safe_name}.checkpoint.json"

    def _save_checkpoint(self, csv_path: Path, state: CheckpointState) -> None:
        if self.config.enable_checkpointing:
            save_json(self._checkpoint_path(csv_path), state.to_dict())

    def _load_checkpoint(self, csv_path: Path) -> CheckpointState | None:
        data = load_json(self._checkpoint_path(csv_path))
        if data is None:
            return None
        try:
            return CheckpointState.from_dict(data)
        except KeyError:
            return None

    def _clear_checkpoint(self, csv_path: Path) -> None:
        path = self._checkpoint_path(csv_path)
        if path.exists():
            path.unlink()


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Process LLM response CSVs and generate tracked Excel workbooks."
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="Input folder containing CSV files (default: ./input)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Output folder for Excel workbooks (default: ./output)",
    )
    parser.add_argument(
        "--model",
        type=str,
        help="Ollama model name (default: qwen2.5:3b)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        help="Number of parallel workers (default: 4)",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        help="LLM temperature (default: 0.0)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        help="Maximum JSON parse retries (default: 3)",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        help="Cache directory (default: ./.cache)",
    )
    parser.add_argument(
        "--update-dictionary",
        action="store_true",
        help="Discover new entities with Ollama and update master_dictionary.json",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default=None,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    return parser


def apply_cli_overrides(config: AppConfig, args: argparse.Namespace) -> AppConfig:
    """Apply CLI overrides to the loaded configuration."""
    if args.input:
        config.input_folder = args.input
    if args.output:
        config.output_folder = args.output
    if args.model:
        config.model = args.model
    if args.workers:
        config.num_workers = args.workers
    if args.temperature is not None:
        config.temperature = args.temperature
    if args.max_retries:
        config.max_retries = args.max_retries
    if args.cache:
        config.cache_folder = args.cache
    if args.update_dictionary:
        config.update_dictionary = True
    if args.log_level:
        config.log_level = args.log_level
    config.ensure_directories()
    return config


def main() -> int:
    """CLI entry point."""
    project_root = Path(__file__).resolve().parent
    args = build_arg_parser().parse_args()
    config = load_config(project_root)
    config = apply_cli_overrides(config, args)

    setup_logging(config.log_level, project_root / "entity_tracker.log")
    logger.info("Starting entity tracker")
    logger.info("Input folder: %s", config.input_folder)
    logger.info("Output folder: %s", config.output_folder)
    logger.info("Model: %s", config.model)

    try:
        app = EntityTrackerApp(config)
        outputs = app.run()
        for path in outputs:
            logger.info("Generated: %s", path)
        return 0
    except Exception as exc:
        logger.exception("Processing failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())

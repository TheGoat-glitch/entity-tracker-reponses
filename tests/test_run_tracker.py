"""Tests for persistent dictionary and application modes."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from run_tracker import EntityTrackerApp, apply_cli_overrides, build_arg_parser
from src.models import AppConfig


def _config(tmp_path: Path, *, update_dictionary: bool) -> AppConfig:
    return AppConfig(
        input_folder=tmp_path / "input",
        output_folder=tmp_path / "output",
        cache_folder=tmp_path / "cache",
        checkpoint_folder=tmp_path / "checkpoints",
        master_dictionary_path=tmp_path / "master_dictionary.json",
        enable_checkpointing=False,
        update_dictionary=update_dictionary,
    )


def _write_csv(input_folder: Path) -> None:
    input_folder.mkdir()
    (input_folder / "responses.csv").write_text(
        'Prompt,Response\n"Shoes?","Nike on Amazon"\n',
        encoding="utf-8",
    )


def test_normal_run_reuses_dictionary_without_ollama(tmp_path: Path) -> None:
    config = _config(tmp_path, update_dictionary=False)
    config.master_dictionary_path.write_text(
        json.dumps({"entities": ["Nike"]}), encoding="utf-8"
    )
    _write_csv(config.input_folder)

    app = EntityTrackerApp(config)
    app.llm.is_available = MagicMock(side_effect=AssertionError("Ollama was called"))
    app.extractor.build_master_dictionary = MagicMock(
        side_effect=AssertionError("extraction was called")
    )
    app.validator.validate_until_stable = MagicMock(
        side_effect=AssertionError("validation was called")
    )

    outputs = app.run()

    assert len(outputs) == 1
    assert outputs[0].exists()
    assert app.llm.is_available.call_count == 0


def test_update_run_merges_and_persists_dictionary(tmp_path: Path) -> None:
    config = _config(tmp_path, update_dictionary=True)
    config.master_dictionary_path.write_text(
        json.dumps({"entities": ["Nike"]}), encoding="utf-8"
    )
    _write_csv(config.input_folder)

    app = EntityTrackerApp(config)
    app.llm.is_available = MagicMock(return_value=True)
    app.extractor.build_master_dictionary = MagicMock(return_value=["Amazon", "nike"])
    app.validator.validate_until_stable = MagicMock(
        side_effect=lambda responses, entities: entities
    )

    app.run()

    assert app.extractor.build_master_dictionary.call_count == 1
    assert app.validator.validate_until_stable.call_args.args[1] == ["Nike", "Amazon"]
    saved = json.loads(config.master_dictionary_path.read_text(encoding="utf-8"))
    assert saved == {"entities": ["Nike", "Amazon"]}


def test_update_dictionary_cli_flag() -> None:
    args = build_arg_parser().parse_args(["--update-dictionary"])
    config = apply_cli_overrides(AppConfig(), args)

    assert config.update_dictionary is True


def test_company_csv_uses_company_dictionary(tmp_path: Path) -> None:
    config = _config(tmp_path, update_dictionary=False)
    config.dictionary_folder = tmp_path / "dictionaries"
    app = EntityTrackerApp(config)

    csv_path = Path("quadlockcase_prompts_insights_ChatGPT_2026-07-23.csv")

    assert app._dictionary_path(csv_path) == (
        config.dictionary_folder / "quadlockcase.json"
    )


def test_company_dictionaries_have_at_least_100_unique_entities() -> None:
    dictionary_folder = Path(__file__).parents[1] / "dictionaries"
    companies = (
        "quadlockcase",
        "princesspolly",
        "minimalistgardener",
        "oneplanet",
        "sukinnaturals",
        "theshedluxe",
    )

    for company in companies:
        data = json.loads(
            (dictionary_folder / f"{company}.json").read_text(encoding="utf-8")
        )
        entities = data["entities"]
        assert len({entity.casefold() for entity in entities}) >= 100
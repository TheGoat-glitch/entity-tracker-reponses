"""Tests for CSV parsing."""

from pathlib import Path

import pytest

from src.models import CSVRow
from src.parser import CSVParser


@pytest.fixture
def parser() -> CSVParser:
    return CSVParser()


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    content = '''Prompt,Response
"What are good running shoes?","Try Nike from Amazon. REI also carries Brooks."
"Where to buy sandals?","Birkenstock at DSW is a solid option."
"Empty case",""
'''
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(content, encoding="utf-8")
    return csv_path


@pytest.fixture
def multiline_csv(tmp_path: Path) -> Path:
    content = '''question,answer
"Multi-line prompt","Line one Nike
Line two Amazon
Line three Nike again"
'''
    csv_path = tmp_path / "multiline.csv"
    csv_path.write_text(content, encoding="utf-8")
    return csv_path


def test_parse_file_detects_columns(parser: CSVParser, sample_csv: Path) -> None:
    rows = parser.parse_file(sample_csv)
    assert len(rows) == 3
    assert isinstance(rows[0], CSVRow)
    assert rows[0].prompt == "What are good running shoes?"
    assert "Nike" in rows[0].response


def test_parse_multiline_cells(parser: CSVParser, multiline_csv: Path) -> None:
    rows = parser.parse_file(multiline_csv)
    assert len(rows) == 1
    assert "Line one Nike" in rows[0].response
    assert "Amazon" in rows[0].response


def test_missing_response_column(tmp_path: Path, parser: CSVParser) -> None:
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text("Prompt,Other\nfoo,bar\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Response column"):
        parser.parse_file(csv_path)


def test_parse_folder(tmp_path: Path, parser: CSVParser) -> None:
    first = tmp_path / "first.csv"
    first.write_text(
        'Prompt,Response\n"What?","Nike from Amazon"\n',
        encoding="utf-8",
    )
    second = tmp_path / "second.csv"
    second.write_text('Prompt,Response\n"a","b Nike"\n', encoding="utf-8")

    results = parser.parse_folder(tmp_path)
    assert len(results) == 2

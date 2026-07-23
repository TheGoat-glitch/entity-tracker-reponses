"""Tests for Excel workbook generation."""

from pathlib import Path

from openpyxl import load_workbook

from src.excel_writer import ExcelWriter
from src.models import TrackingRow, WorkbookData
from src.tracker import PRESENT


def test_excel_writer_creates_formatted_workbook(tmp_path: Path) -> None:
    workbook_data = WorkbookData(
        source_csv=tmp_path / "input.csv",
        entities=["Nike", "Amazon"],
        tracking_rows=[
            TrackingRow(
                row_index=1,
                prompt="Shoes?",
                response="Nike on Amazon",
                entity_presence={"Nike": True, "Amazon": True},
                ordered_positions=["Nike", "Amazon"],
            ),
            TrackingRow(
                row_index=2,
                prompt="More?",
                response="No brands mentioned",
                entity_presence={"Nike": False, "Amazon": False},
                ordered_positions=["No recommendations provided"],
            ),
        ],
        entity_totals={"Nike": 1, "Amazon": 1},
    )

    output_path = tmp_path / "out.xlsx"
    ExcelWriter().write(workbook_data, output_path)

    assert output_path.exists()
    wb = load_workbook(output_path)
    ws = wb.active

    headers = [cell.value for cell in ws[1]]
    assert headers[:3] == ["Row", "Prompt", "Response"]
    assert "Nike" in headers
    assert "Amazon" in headers
    assert "Position1" in headers

    assert ws["D2"].value == PRESENT
    assert ws["E2"].value == PRESENT
    assert ws["F2"].value == "Nike"
    assert ws["G2"].value == "Amazon"

    totals_row = ws.max_row
    assert "Nike: 1" in str(ws.cell(row=totals_row, column=3).value)
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref is not None

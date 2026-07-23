"""Excel workbook generation."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src.logger import get_logger
from src.models import WorkbookData
from src.tracker import EntityTracker, PRESENT

logger = get_logger("excel_writer")


class ExcelWriter:
    """Write tracked entity data to formatted Excel workbooks."""

    HEADER_FONT = Font(bold=True)
    WRAP_ALIGNMENT = Alignment(wrap_text=True, vertical="top")
    MAX_COLUMN_WIDTH = 60

    def write(self, workbook_data: WorkbookData, output_path: Path) -> Path:
        """Generate an Excel workbook from tracking data.

        Args:
            workbook_data: Assembled workbook content.
            output_path: Destination .xlsx path.

        Returns:
            Path to the written workbook.
        """
        logger.info("Writing workbook: %s", output_path.name)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws = wb.active
        ws.title = "Entity Tracking"

        max_positions = self._max_positions(workbook_data)
        headers = self._build_headers(workbook_data.entities, max_positions)
        ws.append(headers)
        self._style_header_row(ws, len(headers))

        for row in workbook_data.tracking_rows:
            values: list[str | int] = [row.row_index, row.prompt, row.response]
            for entity in workbook_data.entities:
                values.append(EntityTracker.presence_symbol(row.entity_presence[entity]))
            for position in range(max_positions):
                if position < len(row.ordered_positions):
                    values.append(row.ordered_positions[position])
                else:
                    values.append("")
            ws.append(values)

        self._append_totals_row(ws, workbook_data, max_positions, len(headers))
        self._apply_sheet_formatting(ws, len(headers))
        wb.save(output_path)
        logger.info("Workbook saved: %s", output_path)
        return output_path

    def write_incremental_row(
        self,
        ws: Worksheet,
        tracking_row,
        entities: list[str],
        max_positions: int,
    ) -> None:
        """Append a single tracking row to an existing worksheet."""
        values: list[str | int] = [
            tracking_row.row_index,
            tracking_row.prompt,
            tracking_row.response,
        ]
        for entity in entities:
            values.append(EntityTracker.presence_symbol(tracking_row.entity_presence[entity]))
        for position in range(max_positions):
            if position < len(tracking_row.ordered_positions):
                values.append(tracking_row.ordered_positions[position])
            else:
                values.append("")
        ws.append(values)

    @staticmethod
    def _max_positions(workbook_data: WorkbookData) -> int:
        if not workbook_data.tracking_rows:
            return 1
        return max(len(row.ordered_positions) for row in workbook_data.tracking_rows)

    @staticmethod
    def _build_headers(entities: list[str], max_positions: int) -> list[str]:
        headers = ["Row", "Prompt", "Response"]
        headers.extend(entities)
        headers.extend(f"Position{i}" for i in range(1, max_positions + 1))
        return headers

    def _style_header_row(self, ws: Worksheet, column_count: int) -> None:
        for col in range(1, column_count + 1):
            cell = ws.cell(row=1, column=col)
            cell.font = self.HEADER_FONT
            cell.alignment = self.WRAP_ALIGNMENT

    def _append_totals_row(
        self,
        ws: Worksheet,
        workbook_data: WorkbookData,
        max_positions: int,
        column_count: int,
    ) -> None:
        """Append a final totals row based on present (✅) counts."""
        totals_text = ", ".join(
            f"{entity}: {count}"
            for entity, count in sorted(
                workbook_data.entity_totals.items(),
                key=lambda item: (-item[1], item[0].casefold()),
            )
            if count > 0
        )
        if not totals_text:
            totals_text = "No entities marked present"

        row_values: list[str] = ["TOTAL PRESENT COUNT", "", totals_text]
        # Pad entity columns
        row_values.extend([""] * len(workbook_data.entities))
        row_values.extend([""] * max_positions)
        ws.append(row_values)

        totals_row_index = ws.max_row
        totals_cell = ws.cell(row=totals_row_index, column=1)
        totals_cell.font = self.HEADER_FONT

    def _apply_sheet_formatting(self, ws: Worksheet, column_count: int) -> None:
        """Apply filters, freeze panes, wrapping, and column sizing."""
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(column_count)}{ws.max_row}"

        for col in range(1, column_count + 1):
            letter = get_column_letter(col)
            max_length = 0
            for cell in ws[letter]:
                if cell.value is not None:
                    text = str(cell.value)
                    max_length = max(max_length, min(len(text), self.MAX_COLUMN_WIDTH))
                cell.alignment = self.WRAP_ALIGNMENT
            ws.column_dimensions[letter].width = min(max(max_length + 2, 10), self.MAX_COLUMN_WIDTH)

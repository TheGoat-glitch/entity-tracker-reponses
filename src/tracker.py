"""Entity presence tracking and workbook data assembly."""

from __future__ import annotations

from src.logger import get_logger
from src.models import CSVRow, TrackingRow, WorkbookData
from src.recommendation_parser import NO_RECOMMENDATIONS, RecommendationParser

logger = get_logger("tracker")

PRESENT = "✅"
ABSENT = "❌"


class EntityTracker:
    """Build tracking rows and aggregate counts for Excel output."""

    def __init__(self, entities: list[str]) -> None:
        self.entities = sorted(entities, key=str.casefold)
        self.parser = RecommendationParser(self.entities)

    def build_tracking_rows(self, csv_rows: list[CSVRow]) -> list[TrackingRow]:
        """Create tracking rows for all CSV rows."""
        tracking_rows: list[TrackingRow] = []
        for row in csv_rows:
            entity_presence = {
                entity: self.parser.entity_present(row.response, entity)
                for entity in self.entities
            }
            ordered_positions = self.parser.parse(row.response)
            tracking_rows.append(
                TrackingRow(
                    row_index=row.row_index,
                    prompt=row.prompt,
                    response=row.response,
                    entity_presence=entity_presence,
                    ordered_positions=ordered_positions,
                )
            )
        return tracking_rows

    def compute_entity_totals(self, tracking_rows: list[TrackingRow]) -> dict[str, int]:
        """Count rows where each entity is marked present."""
        totals = {entity: 0 for entity in self.entities}
        for row in tracking_rows:
            for entity, present in row.entity_presence.items():
                if present:
                    totals[entity] += 1
        return totals

    def build_workbook_data(self, csv_path, csv_rows: list[CSVRow]) -> WorkbookData:
        """Assemble complete workbook data for a CSV file."""
        logger.info("Building tracking data for %d rows...", len(csv_rows))
        tracking_rows = self.build_tracking_rows(csv_rows)
        totals = self.compute_entity_totals(tracking_rows)
        return WorkbookData(
            source_csv=csv_path,
            entities=self.entities,
            tracking_rows=tracking_rows,
            entity_totals=totals,
        )

    @staticmethod
    def presence_symbol(present: bool) -> str:
        """Return the display symbol for entity presence."""
        return PRESENT if present else ABSENT

    @staticmethod
    def is_no_recommendations(positions: list[str]) -> bool:
        """Return True if the row has no recommendations."""
        return len(positions) == 1 and positions[0] == NO_RECOMMENDATIONS

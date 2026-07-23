"""Tests for recommendation ordering and entity presence."""

from src.recommendation_parser import NO_RECOMMENDATIONS, RecommendationParser
from src.tracker import EntityTracker


def test_ordered_occurrences_preserve_every_instance() -> None:
    entities = ["Nike", "Amazon", "DSW", "Birkenstock", "REI"]
    parser = RecommendationParser(entities)
    text = "Nike on Amazon, Nike again, DSW, Birkenstock, and REI"
    ordered = parser.parse(text)
    assert ordered == ["Nike", "Amazon", "Nike", "DSW", "Birkenstock", "REI"]


def test_brand_before_retailer_when_reversed_in_text() -> None:
    entities = ["Nike", "Amazon"]
    parser = RecommendationParser(entities)
    text = "Available on Amazon: Nike running shoes"
    ordered = parser.parse(text)
    assert ordered.index("Nike") < ordered.index("Amazon")


def test_no_recommendations_placeholder() -> None:
    parser = RecommendationParser(["Nike"])
    assert parser.parse("") == [NO_RECOMMENDATIONS]
    assert parser.parse("   ") == [NO_RECOMMENDATIONS]


def test_entity_present_case_insensitive() -> None:
    assert RecommendationParser.entity_present("buy nike shoes", "Nike") is True
    assert RecommendationParser.entity_present("buy adidas shoes", "Nike") is False


def test_tracking_rows_and_totals() -> None:
    from src.models import CSVRow

    rows = [
        CSVRow(row_index=1, prompt="p1", response="Nike and Amazon", source_file="f.csv"),
        CSVRow(row_index=2, prompt="p2", response="Nike only", source_file="f.csv"),
        CSVRow(row_index=3, prompt="p3", response="Nothing here", source_file="f.csv"),
    ]
    tracker = EntityTracker(["Nike", "Amazon"])
    tracking = tracker.build_tracking_rows(rows)
    totals = tracker.compute_entity_totals(tracking)

    assert tracking[0].entity_presence["Nike"] is True
    assert tracking[0].entity_presence["Amazon"] is True
    assert tracking[2].entity_presence["Nike"] is False
    assert totals["Nike"] == 2
    assert totals["Amazon"] == 1
    assert tracking[2].ordered_positions == [NO_RECOMMENDATIONS]

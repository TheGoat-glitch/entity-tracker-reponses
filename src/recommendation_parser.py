"""Deterministic parsing of ordered entity recommendations in response text."""

from __future__ import annotations

import re

from src.logger import get_logger
from src.utils import sentence_spans, strip_ui_artifacts, unique_preserve_order

logger = get_logger("recommendation_parser")

NO_RECOMMENDATIONS = "No recommendations provided"

# Patterns where retailer appears before brand in text but brand must be listed first.
BRAND_RETAILER_PATTERNS: list[tuple[re.Pattern[str], bool]] = [
    # "Nike available on Amazon" -> brand, retailer (natural order)
    (re.compile(r"(?P<brand>[^,.!\n]+?)\s+(?:available\s+on|sold\s+at|sold\s+on|at|from|on)\s+(?P<retailer>[^,.!\n]+)", re.IGNORECASE), False),
    # "Available on Amazon: Nike" -> retailer first in text, brand first in output
    (re.compile(r"(?:available\s+on|sold\s+at|sold\s+on|find\s+at|shop\s+at)\s+(?P<retailer>[^:,.!\n]+)\s*:\s*(?P<brand>[^,.!\n]+)", re.IGNORECASE), True),
    # "Amazon - Nike" or "Amazon | Nike"
    (re.compile(r"(?P<retailer>[^|,\-:!\n]+?)\s*[\-|]\s*(?P<brand>[^,.!\n]+)", re.IGNORECASE), True),
]


class RecommendationParser:
    """Extract ordered entity occurrences from raw response text."""

    def __init__(self, entities: list[str]) -> None:
        self.entities = entities
        self._entity_patterns = self._build_entity_patterns(entities)

    def parse(self, response_text: str) -> list[str]:
        """Return ordered entity occurrences for a response.

        Preserves every textual occurrence without deduplication.
        Applies brand-before-retailer ordering within linked phrases.
        """
        text = strip_ui_artifacts(response_text).strip()
        if not text:
            return [NO_RECOMMENDATIONS]

        occurrences = self._find_occurrences(text)
        if not occurrences:
            return [NO_RECOMMENDATIONS]

        ordered = self._apply_brand_retailer_rules(text, occurrences)
        return ordered if ordered else [NO_RECOMMENDATIONS]

    def _find_occurrences(self, text: str) -> list[tuple[str, int, int]]:
        """Find all entity mentions with start/end positions."""
        spans = sentence_spans(text)
        found: list[tuple[str, int, int, int]] = []

        for entity, pattern in self._entity_patterns:
            for match in pattern.finditer(text):
                start, end = match.span()
                sentence_index = self._sentence_index(spans, start)
                found.append((entity, start, end, sentence_index))

        found.sort(key=lambda item: (item[1], -len(item[0])))
        # Remove overlapping matches, keeping earliest/longest.
        selected: list[tuple[str, int, int, int]] = []
        occupied: list[tuple[int, int]] = []
        for entity, start, end, sentence_index in found:
            if any(not (end <= occ_start or start >= occ_end) for occ_start, occ_end in occupied):
                continue
            selected.append((entity, start, end, sentence_index))
            occupied.append((start, end))

        selected.sort(key=lambda item: item[1])
        return [(entity, start, end) for entity, start, end, _ in selected]

    def _apply_brand_retailer_rules(
        self,
        text: str,
        occurrences: list[tuple[str, int, int]],
    ) -> list[str]:
        """Reorder linked brand/retailer pairs so brand always precedes retailer."""
        if not occurrences:
            return []

        ordered = list(occurrences)

        for pattern, reverse_order in BRAND_RETAILER_PATTERNS:
            if not reverse_order:
                continue
            for match in pattern.finditer(text):
                brand_entity = self._match_entity(match.group("brand").strip())
                retailer_entity = self._match_entity(match.group("retailer").strip())
                if not brand_entity or not retailer_entity:
                    continue

                brand_idx = self._index_in_span(ordered, brand_entity, match.start("brand"), match.end("brand"))
                retailer_idx = self._index_in_span(
                    ordered, retailer_entity, match.start("retailer"), match.end("retailer")
                )
                if brand_idx is None or retailer_idx is None:
                    continue
                if retailer_idx < brand_idx:
                    brand_item = ordered.pop(brand_idx)
                    retailer_idx = self._index_in_span(
                        ordered, retailer_entity, match.start("retailer"), match.end("retailer")
                    )
                    if retailer_idx is None:
                        ordered.insert(brand_idx, brand_item)
                        continue
                    ordered.insert(retailer_idx, brand_item)

        return [entity for entity, _, _ in ordered]

    @staticmethod
    def _index_in_span(
        occurrences: list[tuple[str, int, int]],
        entity: str,
        span_start: int,
        span_end: int,
    ) -> int | None:
        for index, (name, start, end) in enumerate(occurrences):
            if name == entity and not (end <= span_start or start >= span_end):
                return index
        return None

    def _match_entity(self, fragment: str) -> str | None:
        fragment_folded = fragment.casefold()
        for entity in self.entities:
            if entity.casefold() in fragment_folded or fragment_folded in entity.casefold():
                return entity
        return None

    @staticmethod
    def _sentence_index(spans: list[tuple[int, int]], position: int) -> int:
        for index, (start, end) in enumerate(spans):
            if start <= position < end:
                return index
        return 0

    @staticmethod
    def _build_entity_patterns(entities: list[str]) -> list[tuple[str, re.Pattern[str]]]:
        """Build regex patterns for entities, longest names first."""
        sorted_entities = sorted(unique_preserve_order(entities), key=len, reverse=True)
        patterns: list[tuple[str, re.Pattern[str]]] = []
        for entity in sorted_entities:
            escaped = re.escape(entity)
            pattern = re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)
            patterns.append((entity, pattern))
        return patterns

    @staticmethod
    def entity_present(response_text: str, entity: str) -> bool:
        """Check whether an entity appears in response text."""
        text = strip_ui_artifacts(response_text)
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(entity)}(?![A-Za-z0-9])", re.IGNORECASE)
        return pattern.search(text) is not None

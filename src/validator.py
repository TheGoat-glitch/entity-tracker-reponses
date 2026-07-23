"""Validation loop to ensure complete entity dictionary coverage."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from src.llm import OllamaClient, load_prompt_template, render_prompt
from src.logger import get_logger
from src.models import AppConfig
from src.utils import normalize_entity_name, unique_preserve_order

logger = get_logger("validator")


class EntityValidator:
    """Validate and expand the master entity dictionary."""

    def __init__(self, config: AppConfig, llm: OllamaClient) -> None:
        self.config = config
        self.llm = llm
        self._validation_template = load_prompt_template(config.validation_prompt_path)

    def validate_until_stable(self, responses: list[str], entities: list[str]) -> list[str]:
        """Run validation passes until no new entities are discovered.

        Args:
            responses: All response texts to scan.
            entities: Current master entity dictionary.

        Returns:
            Final validated entity dictionary.
        """
        current = list(entities)
        pass_number = 0

        while True:
            pass_number += 1
            logger.info("Validation pass %d", pass_number)
            missing = self._find_missing_entities(responses, current)
            if not missing:
                logger.info("Validation pass %d: No new entities", pass_number)
                break

            logger.info("Validation pass %d: Added %d entities", pass_number, len(missing))
            current.extend(missing)
            current = unique_preserve_order(
                normalize_entity_name(name) for name in current if name.strip()
            )

        return current

    def _find_missing_entities(self, responses: list[str], known_entities: list[str]) -> list[str]:
        """Identify entities missing from the dictionary across all responses."""
        known_block = "\n".join(f"- {name}" for name in known_entities) or "(none)"
        discovered: list[str] = []

        with ThreadPoolExecutor(max_workers=self.config.num_workers) as executor:
            futures = [
                executor.submit(self._validate_single, response, known_block)
                for response in responses
            ]
            for future in as_completed(futures):
                discovered.extend(future.result())

        cleaned = [
            normalize_entity_name(name)
            for name in discovered
            if normalize_entity_name(name)
        ]
        cleaned = unique_preserve_order(cleaned)

        known_folded = {name.casefold() for name in known_entities}
        return [name for name in cleaned if name.casefold() not in known_folded]

    def _validate_single(self, response_text: str, known_block: str) -> list[str]:
        """Run validation LLM call for a single response."""
        prompt = render_prompt(
            self._validation_template,
            response_text=response_text,
            known_entities=known_block,
        )
        parsed = self.llm.generate_json(prompt)
        raw_entities = parsed.get("entities", [])
        if not isinstance(raw_entities, list):
            return []
        return [item for item in raw_entities if isinstance(item, str)]

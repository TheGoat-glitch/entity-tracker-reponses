"""LLM-powered commercial entity extraction with caching."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from src.cache import ExtractionCache
from src.llm import OllamaClient, load_prompt_template, render_prompt
from src.logger import get_logger
from src.models import AppConfig, ExtractionResult
from src.utils import hash_text, normalize_entity_name, unique_preserve_order

logger = get_logger("extractor")


class EntityExtractor:
    """Extract commercial entities from response text using Ollama."""

    def __init__(self, config: AppConfig, cache: ExtractionCache, llm: OllamaClient) -> None:
        self.config = config
        self.cache = cache
        self.llm = llm
        self._extraction_template = load_prompt_template(config.extraction_prompt_path)

    def extract_single(self, response_text: str) -> ExtractionResult:
        """Extract entities from a single response, using cache when available."""
        response_hash = hash_text(response_text)
        cached = self.cache.get(response_text)
        if cached is not None:
            return ExtractionResult(
                response_hash=response_hash,
                entities=list(cached),
                from_cache=True,
            )

        prompt = render_prompt(self._extraction_template, response_text=response_text)
        parsed = self.llm.generate_json(prompt)
        raw_entities = parsed.get("entities", [])
        if not isinstance(raw_entities, list):
            raise ValueError("LLM extraction response missing 'entities' list")

        entities = self._clean_entities(raw_entities)
        self.cache.set(response_text, entities)
        return ExtractionResult(
            response_hash=response_hash,
            entities=entities,
            from_cache=False,
        )

    def extract_batch(
        self,
        responses: list[str],
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[ExtractionResult]:
        """Extract entities from multiple responses in parallel."""
        unique_responses = unique_preserve_order(responses)
        total = len(unique_responses)
        results: list[ExtractionResult] = []
        completed = 0

        with ThreadPoolExecutor(max_workers=self.config.num_workers) as executor:
            future_map = {
                executor.submit(self.extract_single, text): text
                for text in unique_responses
            }
            for future in as_completed(future_map):
                result = future.result()
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    def build_master_dictionary(self, responses: list[str]) -> list[str]:
        """Build a master entity dictionary from all responses."""
        logger.info("Building entity dictionary from %d responses...", len(responses))
        results = self.extract_batch(responses)
        all_entities: list[str] = []
        for result in results:
            all_entities.extend(result.entities)
        master = self._clean_entities(all_entities)
        logger.info("Initial dictionary contains %d entities", len(master))
        return master

    @staticmethod
    def _clean_entities(raw_entities: list) -> list[str]:
        """Normalize and deduplicate entity names."""
        cleaned: list[str] = []
        for item in raw_entities:
            if not isinstance(item, str):
                continue
            name = normalize_entity_name(item)
            if name:
                cleaned.append(name)
        return unique_preserve_order(cleaned)

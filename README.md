# Entity Tracker

Production-quality Python application that processes folders of LLM response CSV files and generates tracked Excel workbooks. Entity extraction runs locally via [Ollama](https://ollama.com/) — no cloud APIs required.

## Features

- Batch processing of all CSV files in an input folder
- Automatic detection of **Prompt** and **Response** columns
- Master entity dictionary built from all responses using a local LLM
- Mandatory validation loop until no new entities are discovered
- Hash-based extraction cache (never calls Ollama twice for identical text)
- Parallel extraction with `ThreadPoolExecutor`
- Checkpointing and resume after interruption
- Excel output with entity tracking columns (✅/❌), ordered position columns, and totals row
- Brand-before-retailer ordering rule for linked mentions
- Configurable model, workers, retries, folders, and more

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com/) installed and running locally
- A compatible Ollama model (default: `qwen3:8b`)

## Installation

### 1. Clone or copy the project

```bash
cd ~/Projects/entity_tracker
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

Or install as a package:

```bash
pip install -e ".[dev]"
```

### 4. Install and start Ollama

**macOS:**

```bash
brew install ollama
ollama serve
```

**Linux:** Follow instructions at https://ollama.com/download

### 5. Download the default model

```bash
ollama pull qwen3:8b
```

You can use any model supported by Ollama; configure it via CLI or environment variable.

## Project Structure

```
entity_tracker/
├── run_tracker.py          # CLI entry point
├── config.py               # Configuration loader
├── requirements.txt
├── README.md
├── pyproject.toml
├── src/
│   ├── parser.py           # CSV parsing
│   ├── extractor.py        # LLM entity extraction + cache
│   ├── validator.py        # Validation loop
│   ├── llm.py              # Ollama client
│   ├── tracker.py          # Entity presence tracking
│   ├── recommendation_parser.py  # Ordered position columns
│   ├── excel_writer.py     # Excel workbook generation
│   ├── cache.py            # Extraction cache
│   ├── logger.py           # Logging setup
│   ├── models.py           # Dataclasses
│   └── utils.py            # Shared utilities
├── prompts/
│   ├── extraction_prompt.txt
│   └── validation_prompt.txt
├── tests/
├── input/                  # Place CSV files here
└── output/                 # Generated workbooks
```

## Usage

### 1. Add CSV files to `input/`

Each CSV must contain **Prompt** and **Response** columns (aliases like `question`/`answer` are also supported).

Example `input/responses.csv`:

```csv
Prompt,Response
"Best running shoes?","Nike is available on Amazon. REI also carries Brooks."
"Sandals?","Try Birkenstock at DSW."
```

### 2. Run the tracker

```bash
python run_tracker.py
```

With options:

```bash
python run_tracker.py \
  --input ./input \
  --output ./output \
  --model qwen3:8b \
  --workers 4 \
  --temperature 0.0 \
  --max-retries 3 \
  --log-level INFO
```

### 3. Collect output

Workbooks are written to `output/` as `{csv_name}_tracked.xlsx`.

## Output Format

Each workbook contains:

| Row | Prompt | Response | Nike | Amazon | REI | Position1 | Position2 | ... |
|-----|--------|----------|------|--------|-----|-----------|-----------|-----|
| 1   | ...    | ...      | ✅   | ✅     | ❌  | Nike      | Amazon    |     |

- **Entity columns:** ✅ if the entity appears anywhere in the response, ❌ otherwise
- **Position columns:** Every textual occurrence in order (never deduplicated)
- **Final row:** Total present counts, e.g. `Nike: 31, Amazon: 28, REI: 12`

If no entities are found in a response, Position1 shows `No recommendations provided`.

## Configuration

Environment variables (all optional):

| Variable | Default | Description |
|----------|---------|-------------|
| `ET_INPUT_FOLDER` | `./input` | Input CSV folder |
| `ET_OUTPUT_FOLDER` | `./output` | Output Excel folder |
| `ET_CACHE_FOLDER` | `./.cache` | Extraction cache |
| `ET_CHECKPOINT_FOLDER` | `./.checkpoints` | Resume checkpoints |
| `ET_MODEL` | `qwen3:8b` | Ollama model |
| `ET_OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API URL |
| `ET_TEMPERATURE` | `0.0` | LLM temperature |
| `ET_MAX_RETRIES` | `3` | JSON parse retries |
| `ET_NUM_WORKERS` | `4` | Parallel workers |
| `ET_REQUEST_TIMEOUT` | `120` | Ollama request timeout (seconds) |
| `ET_ENABLE_CHECKPOINTING` | `true` | Enable resume support |
| `ET_LOG_LEVEL` | `INFO` | Logging level |

## How It Works

1. **Read CSVs** — Parse all files with UTF-8, quoted fields, and multiline cell support
2. **Build entity dictionary** — Extract commercial entities from every unique response via Ollama (cached by response hash)
3. **Validation loop** — Re-scan responses for missing entities; repeat until stable
4. **Track entities** — For each row, mark ✅/❌ and build ordered position columns
5. **Write Excel** — Generate formatted `.xlsx` with filters, frozen header, and totals

## Testing

```bash
pytest
```

With coverage:

```bash
pytest --cov=src --cov-report=term-missing
```

Tests cover CSV parsing, entity extraction, caching, validation, recommendation ordering, tracking, Excel generation, and LLM JSON handling — all without requiring a live Ollama instance.

## Troubleshooting

### `Ollama is not reachable`

- Ensure Ollama is running: `ollama serve`
- Verify the API: `curl http://localhost:11434/api/tags`
- Check `ET_OLLAMA_BASE_URL` if using a non-default host/port

### `model not found`

Pull the model first:

```bash
ollama pull qwen3:8b
```

Or specify an installed model:

```bash
python run_tracker.py --model llama3.2
```

### Malformed JSON from LLM

The application automatically retries up to `ET_MAX_RETRIES` times. Lower temperature (default `0.0`) improves JSON reliability.

### Slow processing on large datasets

- Increase workers: `--workers 8`
- Cached responses are skipped automatically on re-runs
- Checkpoints allow resume after interruption

### Empty entity columns

Ensure responses contain **explicitly named** commercial entities (brands, retailers, companies). Generic terms like "running shoes" are intentionally excluded.

## Logging

Logs are written to stdout and to `entity_tracker.log` in the project root.

Example output:

```
2026-07-23 18:30:01 | INFO     | entity_tracker.parser | Reading CSV: responses.csv
2026-07-23 18:30:02 | INFO     | entity_tracker.extractor | Building entity dictionary from 150 responses...
2026-07-23 18:30:45 | INFO     | entity_tracker.validator | Validation pass 1
2026-07-23 18:30:50 | INFO     | entity_tracker.validator | Validation pass 1: Added 3 entities
2026-07-23 18:30:55 | INFO     | entity_tracker.validator | Validation pass 2: No new entities
2026-07-23 18:30:56 | INFO     | entity_tracker.excel_writer | Writing workbook: responses_tracked.xlsx
2026-07-23 18:30:57 | INFO     | entity_tracker.run_tracker | Done.
```

## License

MIT

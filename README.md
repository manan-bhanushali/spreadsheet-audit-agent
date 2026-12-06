# Workflow Audit & Status Agent

Deterministic spreadsheet auditing paired with structured Gemini synthesis to isolate data exceptions in operational `.xlsx` workbooks, verify exact 1-based Excel row numbers, and draft executive manager status notes.

## Problem

Operational lab and procurement spreadsheets regularly accumulate silent data-integrity defects—blank asset IDs, negative stock quantities, duplicate invoice numbers, and malformed date strings (`"2026-13-45"`, `"TBD"`). Passing raw Excel tables directly to an LLM is brittle:

- Row references drift when 0-based DataFrame indices are confused with 1-based Excel rows (where Row 1 is the header).
- Raw `NaN`, `NaT`, and corrupt cell types break JSON serialization and structured output schemas.
- Unchecked LLM outputs can hallucinate row numbers or miscount totals.

## Approach

1. **Synthetic Lab Inventory Benchmark (`generate_data.py` -> `input_sheet.xlsx`)**
   - Generates 50 rows of college lab hardware inventory records (`item_id`, `item_name`, `category`, `quantity`, `unit_price`, `invoice_no`, `last_updated`, `status`) with zero personal data.
   - Injects 8 deliberate anomalies across 8 distinct Excel rows: 2 blank/`NaN` `item_id`s (rows 8, 29), 2 negative `quantity` values (`-4`, `-12` on rows 14, 35), 2 duplicate `invoice_no` entries (rows 21, 42), and 2 invalid `last_updated` dates (`'2026-13-45'`, `'TBD'` on rows 26, 48).

2. **Deterministic Pandas Pre-Validation (`agent.py`)**
   - `pre_validate_dataframe` resets indices and maps every record to its exact 1-based Excel row (`excel_row = idx + 2`, accounting for the header on Row 1).
   - Sanitizes `NaN`, `NaT`, `Timestamp`, and NumPy scalars into JSON-safe Python primitives (`allow_nan=False`) before prompt construction.
   - Deterministically checks missing critical fields (`item_id`, `item_name`, `invoice_no`), non-positive or non-numeric `quantity`/`unit_price`, case- and whitespace-normalized duplicate `invoice_no` values, and strict calendar date parsing for `last_updated`.

3. **Structured LLM Synthesis & Post-Check (`shared/llm_client.py` + `agent.py`)**
   - Sends only summary counts and sanitized flagged rows to `shared.llm_client.generate_structured` (`gemini-3.5-flash-lite` via `google-genai`) enforcing the `WorkflowReport` / `RowException` Pydantic schema.
   - `shared/llm_client.py` retries transient `503 UNAVAILABLE`, `502`/`504`, and `429 RESOURCE_EXHAUSTED` errors up to 4 attempts with exponential backoff (`2s, 4s, 8s, 16s`).
   - `filter_and_verify_report` silently drops any `RowException` whose `row_number` does not exist in the Pandas-flagged row set and pins KPI counts (`total_rows`, `valid_rows`, `flagged_count`) to the deterministic audit totals.

4. **Executive Streamlit Frontend (`app.py`)**
   - Clean SaaS UI (`Workflow Audit & Status Agent`) with minimal sidebar (`Schema & Error Guardrails Active` badge), side-by-side `.xlsx` upload and `Load Sample Lab Inventory Sheet` button, 3 KPI cards, color-highlighted Flagged Exceptions table, Manager Status Note card with `.txt` report download, and collapsible `View Structured JSON Output` expander.

## What Failed (Failure Modes Observed & Fixed)

1. **Row-Index Off-by-One Shift Due to Excel Headers**
   - *Failure*: Raw Pandas `df.index` starts at `0`, while 1-based list indexing starts at `1`—both misalign with Excel spreadsheets where Row 1 is the column header and the first data record lives on **Row 2**.
   - *Fix*: Enforced `excel_row = idx + 2` on a reset index in `pre_validate_dataframe` and added `row_number >= 2` validation on `RowException`, plus explicit multi-row alignment tests (`eval_set.csv` cases 10, 12, 19, 24, 25).
2. **JSON Schema Breaks on Raw `NaN` Cells Before Pandas Pre-Indexing**
   - *Failure*: Passing un-sanitized Pandas `float('nan')`, `pd.NA`, or `pd.Timestamp` values into JSON payloads produces invalid `NaN` tokens or `TypeError` serialization failures before the LLM call.
   - *Fix*: Added `_is_missing` and `_sanitize_value` in `agent.py` and verified all payloads serialize cleanly with `json.dumps(..., allow_nan=False)`.
3. **Numeric Date Coercion Trap (`12345` -> `1970-01-01`)**
   - *Failure*: Calling `pd.to_datetime(12345)` treats bare integers as Unix epoch nanoseconds rather than flagging them as invalid dates.
   - *Fix*: `_parse_valid_date` rejects numeric/boolean primitives and digit-only strings before strict `datetime.strptime` / ISO-8601 calendar checks (`eval_set.csv` case 23).
4. **Transient `503 UNAVAILABLE` and `429 RESOURCE_EXHAUSTED` API Spikes**
   - *Failure*: During the 25-case live evaluation run, the Gemini API raised both `503 UNAVAILABLE` (case 1) and `429 RESOURCE_EXHAUSTED` free-tier 15 RPM throttling (case 16).
   - *Fix*: `shared/llm_client.py` automatically recovered via exponential backoff (`2s`, `4s`), completing all 25 cases without manual intervention.

## Accuracy

- **Live Evaluation (`eval_set.csv`)**: **25 / 25 Right (100.0%)**
  - Covers valid rows (`id` 1–5), missing/blank/`NaN` fields (`id` 6–10), negative/zero/non-numeric quantities and prices (`id` 11–15), exact/case/multi-row duplicate invoices (`id` 16–19), corrupt/impossible dates (`id` 20–23), multi-field row alignment (`id` 24), and full 50-row `input_sheet.xlsx` end-to-end audit (`id` 25).
  - Observed per-case latency ranged from `0.821s` to `7.159s` (including backoff recovery on rate-limited case 16).

## Project Structure

```text
├── agent.py                     # Deterministic Pandas pre-validator, Pydantic schema, post-check & CLI
├── app.py                       # Executive Streamlit UI (Workflow Audit & Status Agent)
├── evaluate.py                  # 25-case live benchmark runner
├── eval_set.csv                 # Evaluation results (25/25 Right)
├── generate_data.py             # Synthetic 50-row lab inventory workbook generator
├── input_sheet.xlsx             # Generated sample workbook with 8 anomalies
├── requirements.txt             # Python dependencies
├── shared/
│   ├── __init__.py
│   └── llm_client.py            # Structured Gemini client with 4-attempt exponential backoff
└── tests/
    ├── test_app.py              # Streamlit AppTest UI checks
    └── test_workflow_agent.py   # Validator, post-check, dataset, and retry unit tests
```

## Quickstart

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure API key** in `.env` at the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
3. **Generate sample workbook (optional, already included)**
   ```bash
   python generate_data.py
   ```
4. **Launch the Streamlit app**
   ```bash
   streamlit run app.py
   ```
5. **Run unit tests or live evaluation**
   ```bash
   python -m unittest discover -s tests -v
   python evaluate.py
   ```

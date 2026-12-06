"""25-case live evaluation harness for the Workflow Audit & Status Agent."""

from __future__ import annotations

import csv
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agent  # noqa: E402

EVAL_CSV_PATH = PROJECT_ROOT / "eval_set.csv"


@dataclass(frozen=True)
class EvalCase:
    case_id: int
    test_case: str
    expected_issue: str
    df: pd.DataFrame
    expected_flagged_count: int
    expected_row_fields: set[tuple[int, str]]


def _row(
    item_id: Any = "LAB-2001",
    item_name: Any = "Digital Oscilloscope 100MHz",
    category: Any = "Electronics Lab",
    quantity: Any = 5,
    unit_price: Any = 420.00,
    invoice_no: Any = "INV-2026-2001",
    last_updated: Any = "2026-10-15",
    status: Any = "In Stock",
) -> dict[str, Any]:
    return {
        "item_id": item_id,
        "item_name": item_name,
        "category": category,
        "quantity": quantity,
        "unit_price": unit_price,
        "invoice_no": invoice_no,
        "last_updated": last_updated,
        "status": status,
    }


def build_eval_cases() -> list[EvalCase]:
    """Build 25 benchmark test cases covering valid rows and all anomaly classes."""
    cases: list[EvalCase] = [
        # 1-5: Valid rows
        EvalCase(
            1,
            "Single valid lab hardware row",
            "No exceptions (0 flagged)",
            pd.DataFrame([_row()]),
            0,
            set(),
        ),
        EvalCase(
            2,
            "Three clean consecutive inventory rows",
            "No exceptions (0 flagged)",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-2001"),
                _row(item_id="LAB-2002", item_name="Logic Analyzer", invoice_no="INV-2026-2002", quantity=10),
                _row(item_id="LAB-2003", item_name="Soldering Station", invoice_no="INV-2026-2003", quantity=8),
            ]),
            0,
            set(),
        ),
        EvalCase(
            3,
            "Valid Excel Timestamp cell in last_updated",
            "No exceptions (0 flagged)",
            pd.DataFrame([_row(last_updated=pd.Timestamp("2026-11-02"))]),
            0,
            set(),
        ),
        EvalCase(
            4,
            "Valid currency-formatted unit_price ($1,250.00)",
            "No exceptions (0 flagged)",
            pd.DataFrame([_row(unit_price="$1,250.00")]),
            0,
            set(),
        ),
        EvalCase(
            5,
            "Valid slash-formatted date (2026/10/28) and integer quantity",
            "No exceptions (0 flagged)",
            pd.DataFrame([_row(last_updated="2026/10/28", quantity=12)]),
            0,
            set(),
        ),
        # 6-10: Missing fields
        EvalCase(
            6,
            "Blank NaN item_id in row 2",
            "Row 2 flagged for missing item_id",
            pd.DataFrame([_row(item_id=float("nan"))]),
            1,
            {(2, "item_id")},
        ),
        EvalCase(
            7,
            "Whitespace-only item_id in row 2",
            "Row 2 flagged for blank item_id",
            pd.DataFrame([_row(item_id="   ")]),
            1,
            {(2, "item_id")},
        ),
        EvalCase(
            8,
            "Literal 'None' string in item_id",
            "Row 2 flagged for missing item_id",
            pd.DataFrame([_row(item_id="None")]),
            1,
            {(2, "item_id")},
        ),
        EvalCase(
            9,
            "Missing NaN item_name with valid item_id",
            "Row 2 flagged for missing item_name",
            pd.DataFrame([_row(item_name=None)]),
            1,
            {(2, "item_name")},
        ),
        EvalCase(
            10,
            "Missing blank invoice_no in row 3 after clean row 2",
            "Row 3 flagged for missing invoice_no",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-2001"),
                _row(item_id="LAB-2002", item_name="Arduino Mega Kit", invoice_no=""),
            ]),
            1,
            {(3, "invoice_no")},
        ),
        # 11-15: Negative / non-positive quantities & prices
        EvalCase(
            11,
            "Negative quantity (-4) on single row",
            "Row 2 flagged for negative quantity (-4)",
            pd.DataFrame([_row(quantity=-4)]),
            1,
            {(2, "quantity")},
        ),
        EvalCase(
            12,
            "Negative quantity (-12) on row 3 after clean row 2",
            "Row 3 flagged for negative quantity (-12)",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-2001"),
                _row(item_id="LAB-2002", item_name="GPU Compute Node", quantity=-12, invoice_no="INV-2026-2002"),
            ]),
            1,
            {(3, "quantity")},
        ),
        EvalCase(
            13,
            "Zero quantity (0) requiring stock verification",
            "Row 2 flagged for zero quantity",
            pd.DataFrame([_row(quantity=0)]),
            1,
            {(2, "quantity")},
        ),
        EvalCase(
            14,
            "Negative unit_price (-199.50)",
            "Row 2 flagged for non-positive unit_price",
            pd.DataFrame([_row(unit_price=-199.50)]),
            1,
            {(2, "unit_price")},
        ),
        EvalCase(
            15,
            "Corrupt non-numeric quantity ('twelve')",
            "Row 2 flagged for non-numeric quantity",
            pd.DataFrame([_row(quantity="twelve")]),
            1,
            {(2, "quantity")},
        ),
        # 16-19: Duplicate invoices
        EvalCase(
            16,
            "Exact duplicate invoice_no across two rows",
            "Row 3 flagged for duplicate invoice_no",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-5001"),
                _row(item_id="LAB-2002", item_name="Power Supply", invoice_no="INV-2026-5001"),
            ]),
            1,
            {(3, "invoice_no")},
        ),
        EvalCase(
            17,
            "Case and whitespace-variant duplicate invoice_no",
            "Row 3 flagged for duplicate invoice_no",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-5002"),
                _row(item_id="LAB-2002", item_name="Multimeter", invoice_no=" inv-2026-5002 "),
            ]),
            1,
            {(3, "invoice_no")},
        ),
        EvalCase(
            18,
            "Three rows sharing identical invoice_no",
            "Rows 3 and 4 flagged for duplicate invoice_no",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-5003"),
                _row(item_id="LAB-2002", item_name="LiDAR Sensor", invoice_no="INV-2026-5003"),
                _row(item_id="LAB-2003", item_name="Stepper Kit", invoice_no="INV-2026-5003"),
            ]),
            2,
            {(3, "invoice_no"), (4, "invoice_no")},
        ),
        EvalCase(
            19,
            "Duplicate invoice_no on row 4 separated by clean row 3",
            "Row 4 flagged for duplicate invoice_no",
            pd.DataFrame([
                _row(item_id="LAB-2001", invoice_no="INV-2026-5010"),
                _row(item_id="LAB-2002", item_name="FPGA Board", invoice_no="INV-2026-5011"),
                _row(item_id="LAB-2003", item_name="Clamp Meter", invoice_no="INV-2026-5010"),
            ]),
            1,
            {(4, "invoice_no")},
        ),
        # 20-23: Corrupt dates
        EvalCase(
            20,
            "Impossible calendar date ('2026-13-45')",
            "Row 2 flagged for invalid last_updated date",
            pd.DataFrame([_row(last_updated="2026-13-45")]),
            1,
            {(2, "last_updated")},
        ),
        EvalCase(
            21,
            "Placeholder string date ('TBD')",
            "Row 2 flagged for invalid last_updated date",
            pd.DataFrame([_row(last_updated="TBD")]),
            1,
            {(2, "last_updated")},
        ),
        EvalCase(
            22,
            "Invalid leap/month day ('2026-02-30')",
            "Row 2 flagged for invalid last_updated date",
            pd.DataFrame([_row(last_updated="2026-02-30")]),
            1,
            {(2, "last_updated")},
        ),
        EvalCase(
            23,
            "Raw numeric timestamp trap (12345) in last_updated",
            "Row 2 flagged for non-date numeric value in last_updated",
            pd.DataFrame([_row(last_updated=12345)]),
            1,
            {(2, "last_updated")},
        ),
        # 24-25: Multi-anomaly & full workbook end-to-end
        EvalCase(
            24,
            "Multi-field anomaly on Excel row 4 (negative quantity + corrupt date)",
            "Row 4 flagged for both quantity and last_updated",
            pd.DataFrame([
                _row(item_id="LAB-3001", invoice_no="INV-2026-3001"),
                _row(item_id="LAB-3002", item_name="Microscope", invoice_no="INV-2026-3002"),
                _row(
                    item_id="LAB-3003",
                    item_name="Spectrophotometer",
                    quantity=-7,
                    invoice_no="INV-2026-3003",
                    last_updated="TBD",
                ),
            ]),
            1,
            {(4, "quantity"), (4, "last_updated")},
        ),
        EvalCase(
            25,
            "Full 50-row synthetic workbook (input_sheet.xlsx)",
            "8 rows flagged: rows 8 & 29 (item_id), 14 & 35 (quantity), 21 & 42 (invoice_no), 26 & 48 (last_updated)",
            agent.load_excel_dataframe(PROJECT_ROOT / "input_sheet.xlsx"),
            8,
            {
                (8, "item_id"),
                (14, "quantity"),
                (21, "invoice_no"),
                (26, "last_updated"),
                (29, "item_id"),
                (35, "quantity"),
                (42, "invoice_no"),
                (48, "last_updated"),
            },
        ),
    ]
    return cases


def run_evaluation(output_csv: Path = EVAL_CSV_PATH) -> tuple[int, int]:
    """Run all 25 test cases through the live agent and write eval_set.csv."""
    cases = build_eval_cases()
    rows_out: list[dict[str, Any]] = []
    passed = 0

    for case in cases:
        start = time.perf_counter()
        notes = ""
        verdict = "Wrong"
        actual_summary = ""
        try:
            report, _ = agent.audit_dataframe(case.df)
            elapsed = round(time.perf_counter() - start, 3)

            actual_pairs = {(exc.row_number, exc.field) for exc in report.exceptions}
            count_ok = report.flagged_count == case.expected_flagged_count
            pairs_ok = actual_pairs == case.expected_row_fields

            if count_ok and pairs_ok and bool(report.manager_status_note):
                verdict = "Right"
                passed += 1
                notes = "Exact row numbers, fields, and counts verified."
            else:
                notes = (
                    f"Mismatch: expected count={case.expected_flagged_count} "
                    f"pairs={sorted(case.expected_row_fields)}; "
                    f"got count={report.flagged_count} pairs={sorted(actual_pairs)}"
                )

            if report.exceptions:
                actual_summary = "; ".join(
                    f"Row {e.row_number} ({e.field}, {e.severity}): {e.issue}"
                    for e in report.exceptions
                )
            else:
                actual_summary = f"0 flagged ({report.valid_rows}/{report.total_rows} clean)"
        except Exception as exc:
            elapsed = round(time.perf_counter() - start, 3)
            actual_summary = f"ERROR: {exc}"
            notes = f"Execution error: {type(exc).__name__}"

        rows_out.append(
            {
                "id": case.case_id,
                "test_case": case.test_case,
                "expected_issue": case.expected_issue,
                "actual_output": actual_summary,
                "verdict": verdict,
                "latency_sec": elapsed,
                "notes": notes,
            }
        )
        print(f"[{case.case_id:02d}/25] {verdict} ({elapsed:.2f}s) - {case.test_case}")

    fieldnames = [
        "id",
        "test_case",
        "expected_issue",
        "actual_output",
        "verdict",
        "latency_sec",
        "notes",
    ]
    with output_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)

    return passed, len(cases)


if __name__ == "__main__":
    passed_count, total_count = run_evaluation()
    pct = (passed_count / total_count * 100) if total_count else 0.0
    print(f"Evaluation complete: {passed_count}/{total_count} Right ({pct:.1f}%) -> {EVAL_CSV_PATH}")

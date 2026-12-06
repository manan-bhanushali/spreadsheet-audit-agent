"""Spreadsheet Workflow Audit & Status Agent with deterministic Pandas pre-validation."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, BinaryIO, Literal

import pandas as pd
from pydantic import BaseModel, Field

_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from shared.llm_client import generate_structured  # noqa: E402

EXPECTED_COLUMNS: tuple[str, ...] = (
    "item_id",
    "item_name",
    "category",
    "quantity",
    "unit_price",
    "invoice_no",
    "last_updated",
    "status",
)

_BLANK_MARKERS = {"", "nan", "nat", "none", "null"}
_INVALID_DATE_MARKERS = {"tbd", "n/a", "na", "pending", "unknown", "invalid"}
_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)


class RowException(BaseModel):
    """Single validated exception tied to an exact 1-based Excel row number."""

    row_number: int = Field(ge=2, description="Exact 1-based Excel row number (header is row 1).")
    item_name: str = Field(description="Hardware or inventory item name from the flagged row.")
    field: str = Field(description="Column name where the anomaly occurred.")
    severity: Literal["High", "Medium"] = Field(description="Operational severity of the anomaly.")
    issue: str = Field(description="Clear, concise explanation of the data issue.")


class WorkflowReport(BaseModel):
    """Structured workflow audit report produced by the agent."""

    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    flagged_count: int = Field(ge=0)
    exceptions: list[RowException] = Field(default_factory=list)
    manager_status_note: str = Field(
        description="Concise executive status note summarizing audit health and remediation priorities."
    )


@dataclass(frozen=True)
class DeterministicFinding:
    """Internal deterministic anomaly record produced by Pandas pre-validation."""

    row_number: int
    item_name: str
    field: str
    severity: Literal["High", "Medium"]
    issue: str
    row_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PreAuditResult:
    """Summary and flagged rows from deterministic Pandas pre-validation."""

    total_rows: int
    valid_rows: int
    flagged_count: int
    flagged_row_numbers: frozenset[int]
    findings: list[DeterministicFinding]
    flagged_rows_payload: list[dict[str, Any]]


def _is_missing(value: Any) -> bool:
    """Return True if a cell is NaN, NaT, None, or blank/null-like string."""
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    if isinstance(value, str) and value.strip().lower() in _BLANK_MARKERS:
        return True
    return False


def _sanitize_value(value: Any) -> Any:
    """Convert any Pandas/NumPy/Excel cell into a JSON-safe Python primitive without crashing on NaN."""
    if _is_missing(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value
    if hasattr(value, "item"):
        try:
            return _sanitize_value(value.item())
        except Exception:
            pass
    return str(value).strip()


def _parse_number(value: Any) -> tuple[bool, float | None]:
    """Safely parse a numeric cell, returning (is_valid_number, float_value)."""
    if _is_missing(value) or isinstance(value, bool):
        return False, None
    if isinstance(value, (int, float)):
        fval = float(value)
        if math.isnan(fval) or math.isinf(fval):
            return False, None
        return True, fval
    if hasattr(value, "item"):
        try:
            return _parse_number(value.item())
        except Exception:
            return False, None
    text = str(value).strip().replace(",", "")
    if text.startswith("$"):
        text = text[1:].strip()
    try:
        fval = float(text)
    except ValueError:
        return False, None
    if math.isnan(fval) or math.isinf(fval):
        return False, None
    return True, fval


def _parse_valid_date(value: Any) -> tuple[bool, str]:
    """Validate whether a cell holds a real calendar date without crashing on corrupt values."""
    if _is_missing(value):
        return False, "Missing or blank date value"
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return False, "Invalid NaT date value"
        return True, value.strftime("%Y-%m-%d")
    if isinstance(value, (datetime, date)):
        if 1990 <= value.year <= 2100:
            return True, value.strftime("%Y-%m-%d")
        return False, f"Out-of-range date '{value.isoformat()}'"
    if isinstance(value, (bool, int, float)):
        return False, f"Non-date numeric or boolean value '{value}'"

    text = str(value).strip()
    if text.lower() in _INVALID_DATE_MARKERS or text.isdigit():
        return False, f"Invalid date string '{text}'"

    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            if 1990 <= parsed.year <= 2100:
                return True, parsed.strftime("%Y-%m-%d")
            return False, f"Out-of-range date '{text}'"
        except ValueError:
            continue

    try:
        parsed_dt = pd.to_datetime(text, format="ISO8601", errors="raise")
        if not pd.isna(parsed_dt) and 1990 <= parsed_dt.year <= 2100:
            return True, parsed_dt.strftime("%Y-%m-%d")
    except Exception:
        pass

    return False, f"Unparseable date string '{text}'"


def normalize_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with stripped, lowercased column names and verified schema columns."""
    renamed = df.copy()
    renamed.columns = [str(col).strip().lower() for col in renamed.columns]
    missing_cols = [col for col in EXPECTED_COLUMNS if col not in renamed.columns]
    if missing_cols:
        raise ValueError(
            "Spreadsheet is missing required columns: " + ", ".join(missing_cols)
        )
    return renamed


def pre_validate_dataframe(df: pd.DataFrame) -> PreAuditResult:
    """Deterministically inspect every row using exact 1-based Excel row numbers (row 1 = header)."""
    clean_df = normalize_dataframe_columns(df).reset_index(drop=True)
    total_rows = len(clean_df)

    findings: list[DeterministicFinding] = []
    flagged_rows_map: dict[int, dict[str, Any]] = {}
    seen_invoices: dict[str, int] = {}

    for idx in range(total_rows):
        excel_row = idx + 2  # Excel Row 1 is the header; DataFrame index 0 is Excel Row 2.
        row = clean_df.iloc[idx]

        sanitized_row = {col: _sanitize_value(row[col]) for col in EXPECTED_COLUMNS}
        raw_name = sanitized_row.get("item_name")
        display_name = str(raw_name) if raw_name is not None else "<Missing Item Name>"

        row_issues: list[tuple[str, Literal["High", "Medium"], str]] = []

        # 1. Missing item_id / item_name / invoice_no
        if _is_missing(row["item_id"]):
            row_issues.append(
                ("item_id", "High", "Missing or blank item_id; asset cannot be uniquely tracked.")
            )
        if _is_missing(row["item_name"]):
            row_issues.append(
                ("item_name", "High", "Missing or blank item_name; hardware description is required.")
            )

        # 2. Non-positive or corrupt quantity
        qty_ok, qty_val = _parse_number(row["quantity"])
        if not qty_ok or qty_val is None:
            row_issues.append(
                (
                    "quantity",
                    "High",
                    f"Missing or non-numeric quantity ({sanitized_row.get('quantity')!r}).",
                )
            )
        elif qty_val < 0:
            display_qty = int(qty_val) if qty_val.is_integer() else qty_val
            row_issues.append(
                (
                    "quantity",
                    "High",
                    f"Negative quantity ({display_qty}); stock count cannot be below zero.",
                )
            )
        elif qty_val == 0:
            row_issues.append(
                (
                    "quantity",
                    "Medium",
                    "Zero quantity (0); confirm depletion or update item status.",
                )
            )

        # 3. Non-positive or corrupt unit_price
        price_ok, price_val = _parse_number(row["unit_price"])
        if not price_ok or price_val is None:
            row_issues.append(
                (
                    "unit_price",
                    "High",
                    f"Missing or non-numeric unit_price ({sanitized_row.get('unit_price')!r}).",
                )
            )
        elif price_val <= 0:
            row_issues.append(
                (
                    "unit_price",
                    "High" if price_val < 0 else "Medium",
                    f"Non-positive unit_price ({price_val}); procurement cost must be greater than zero.",
                )
            )

        # 4. Missing or duplicate invoice_no
        if _is_missing(row["invoice_no"]):
            row_issues.append(
                ("invoice_no", "High", "Missing or blank invoice_no; audit trail is incomplete.")
            )
        else:
            invoice_text = str(sanitized_row["invoice_no"]).strip()
            invoice_key = invoice_text.upper()
            if invoice_key in seen_invoices:
                first_row = seen_invoices[invoice_key]
                row_issues.append(
                    (
                        "invoice_no",
                        "High",
                        f"Duplicate invoice_no '{invoice_text}' (first recorded on Excel row {first_row}).",
                    )
                )
            else:
                seen_invoices[invoice_key] = excel_row

        # 5. Invalid last_updated date
        date_ok, date_msg = _parse_valid_date(row["last_updated"])
        if not date_ok:
            row_issues.append(
                ("last_updated", "Medium", f"Invalid last_updated date: {date_msg}.")
            )

        if row_issues:
            flagged_rows_map[excel_row] = {
                "excel_row_number": excel_row,
                "record": sanitized_row,
                "detected_issues": [
                    {"field": f, "severity": sev, "issue": msg} for f, sev, msg in row_issues
                ],
            }
            for field_name, severity, issue_msg in row_issues:
                findings.append(
                    DeterministicFinding(
                        row_number=excel_row,
                        item_name=display_name,
                        field=field_name,
                        severity=severity,
                        issue=issue_msg,
                        row_snapshot=sanitized_row,
                    )
                )

    flagged_row_numbers = frozenset(flagged_rows_map.keys())
    flagged_count = len(flagged_row_numbers)
    valid_rows = total_rows - flagged_count

    return PreAuditResult(
        total_rows=total_rows,
        valid_rows=valid_rows,
        flagged_count=flagged_count,
        flagged_row_numbers=flagged_row_numbers,
        findings=findings,
        flagged_rows_payload=list(flagged_rows_map.values()),
    )


def filter_and_verify_report(
    report: WorkflowReport, pre_audit: PreAuditResult
) -> WorkflowReport:
    """Post-check: silently drop any exception whose row_number was not flagged by Pandas."""
    verified_exceptions = [
        exc for exc in report.exceptions if exc.row_number in pre_audit.flagged_row_numbers
    ]
    return WorkflowReport(
        total_rows=pre_audit.total_rows,
        valid_rows=pre_audit.valid_rows,
        flagged_count=pre_audit.flagged_count,
        exceptions=verified_exceptions,
        manager_status_note=report.manager_status_note.strip(),
    )


def _build_audit_prompt(pre_audit: PreAuditResult) -> str:
    """Construct the JSON-safe prompt containing only summary counts and Pandas-flagged rows."""
    payload = {
        "summary_counts": {
            "total_rows": pre_audit.total_rows,
            "valid_rows": pre_audit.valid_rows,
            "flagged_count": pre_audit.flagged_count,
        },
        "flagged_rows": pre_audit.flagged_rows_payload,
    }
    serialized = json.dumps(payload, indent=2, allow_nan=False)
    return (
        "You are auditing a lab hardware inventory spreadsheet based strictly on the "
        "deterministic pre-validation results below.\n\n"
        "Instructions:\n"
        "1. Preserve the exact total_rows, valid_rows, and flagged_count values.\n"
        "2. For every anomaly in flagged_rows, emit a RowException using the exact "
        "excel_row_number as row_number, the exact item_name (or '<Missing Item Name>' if null), "
        "the exact field name, severity ('High' or 'Medium'), and a clear, actionable issue description.\n"
        "3. Never invent or guess additional row numbers not present in flagged_rows.\n"
        "4. Write a concise, executive-ready manager_status_note (3-4 sentences) summarizing overall "
        "dataset health, the exact exception breakdown, and immediate remediation priorities.\n\n"
        f"PRE-VALIDATION PAYLOAD:\n{serialized}"
    )


def audit_dataframe(
    df: pd.DataFrame,
    *,
    model: str | None = None,
) -> tuple[WorkflowReport, PreAuditResult]:
    """Run deterministic Pandas pre-validation, LLM structured synthesis, and row post-check."""
    pre_audit = pre_validate_dataframe(df)
    prompt = _build_audit_prompt(pre_audit)
    system_instruction = (
        "You are an Operations & Inventory Audit Analyst. Return only valid structured JSON "
        "matching the WorkflowReport schema. Ground every row_number and issue strictly in the "
        "provided pre-validation payload."
    )
    raw_report = generate_structured(
        prompt=prompt,
        schema=WorkflowReport,
        system_instruction=system_instruction,
        model=model,
        temperature=0.1,
    )
    verified_report = filter_and_verify_report(raw_report, pre_audit)
    return verified_report, pre_audit


def load_excel_dataframe(source: Path | str | BinaryIO) -> pd.DataFrame:
    """Load an Excel (.xlsx) workbook into a DataFrame while preserving raw cell types safely."""
    return pd.read_excel(source, engine="openpyxl", keep_default_na=True)


def audit_spreadsheet(
    source: Path | str | BinaryIO,
    *,
    model: str | None = None,
) -> tuple[WorkflowReport, PreAuditResult]:
    """Load an .xlsx file and run the full deterministic + LLM workflow audit pipeline."""
    df = load_excel_dataframe(source)
    return audit_dataframe(df, model=model)


def format_status_report_text(report: WorkflowReport, source_name: str = "input_sheet.xlsx") -> str:
    """Format a clean plain-text executive status report for .txt download."""
    lines = [
        "WORKFLOW AUDIT & EXECUTIVE STATUS REPORT",
        "=" * 48,
        f"Source File        : {source_name}",
        f"Total Rows Audited : {report.total_rows}",
        f"Clean Rows         : {report.valid_rows}",
        f"Exceptions Flagged : {report.flagged_count}",
        "",
        "MANAGER STATUS NOTE",
        "-" * 48,
        report.manager_status_note,
        "",
        "FLAGGED EXCEPTIONS",
        "-" * 48,
    ]
    if not report.exceptions:
        lines.append("No data exceptions detected.")
    else:
        for exc in report.exceptions:
            lines.append(
                f"- Row {exc.row_number} | [{exc.severity}] {exc.item_name} "
                f"({exc.field}): {exc.issue}"
            )
    return "\n".join(lines) + "\n"


def _main() -> None:
    parser = argparse.ArgumentParser(description="Audit an .xlsx inventory spreadsheet.")
    parser.add_argument(
        "xlsx_path",
        nargs="?",
        default=str(_PROJECT_ROOT / "input_sheet.xlsx"),
        help="Path to the .xlsx spreadsheet to audit.",
    )
    args = parser.parse_args()
    report, _ = audit_spreadsheet(Path(args.xlsx_path))
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    _main()

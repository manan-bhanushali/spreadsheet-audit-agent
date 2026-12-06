"""Unit tests for data generation, Pandas pre-validation, post-checks, and LLM retries."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agent  # noqa: E402
import generate_data  # noqa: E402
from shared import llm_client  # noqa: E402


class TestDatasetAndAudit(unittest.TestCase):
    def test_generated_dataset_has_50_rows_and_8_anomalies(self) -> None:
        df = generate_data.build_inventory_dataframe()
        self.assertEqual(len(df), 50)
        self.assertEqual(tuple(df.columns), agent.EXPECTED_COLUMNS)

        pre_audit = agent.pre_validate_dataframe(df)
        self.assertEqual(pre_audit.total_rows, 50)
        self.assertEqual(pre_audit.valid_rows, 42)
        self.assertEqual(pre_audit.flagged_count, 8)
        self.assertEqual(pre_audit.flagged_row_numbers, frozenset({8, 14, 21, 26, 29, 35, 42, 48}))

        # Payload must serialize cleanly with allow_nan=False
        serialized = json.dumps(pre_audit.flagged_rows_payload, allow_nan=False)
        self.assertIn("2026-13-45", serialized)
        self.assertIn("TBD", serialized)

    def test_exact_1_based_excel_row_numbers_and_nan_safety(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "item_id": "LAB-01",
                    "item_name": "Oscilloscope",
                    "category": "Electronics",
                    "quantity": 5,
                    "unit_price": 400.0,
                    "invoice_no": "INV-1",
                    "last_updated": "2026-10-01",
                    "status": "In Stock",
                },
                {
                    "item_id": float("nan"),
                    "item_name": None,
                    "category": "Optics",
                    "quantity": -4,
                    "unit_price": 0,
                    "invoice_no": "INV-1",
                    "last_updated": "2026-13-45",
                    "status": "Low Stock",
                },
            ]
        )
        # Non-default index should still map first data row to Excel row 2, second to Excel row 3
        df.index = [10, 20]
        pre_audit = agent.pre_validate_dataframe(df)
        self.assertEqual(pre_audit.total_rows, 2)
        self.assertEqual(pre_audit.valid_rows, 1)
        self.assertEqual(pre_audit.flagged_count, 1)
        self.assertEqual(pre_audit.flagged_row_numbers, frozenset({3}))
        fields = {f.field for f in pre_audit.findings}
        self.assertEqual(
            fields,
            {"item_id", "item_name", "quantity", "unit_price", "invoice_no", "last_updated"},
        )
        json.dumps(pre_audit.flagged_rows_payload, allow_nan=False)

    def test_post_check_silently_filters_hallucinated_row_numbers(self) -> None:
        df = generate_data.build_inventory_dataframe()
        pre_audit = agent.pre_validate_dataframe(df)

        hallucinated_report = agent.WorkflowReport(
            total_rows=999,
            valid_rows=900,
            flagged_count=99,
            exceptions=[
                agent.RowException(
                    row_number=8,
                    item_name="Raspberry Pi 5 8GB Lab Bundle",
                    field="item_id",
                    severity="High",
                    issue="Missing item_id.",
                ),
                agent.RowException(
                    row_number=2,  # clean row hallucination
                    item_name="Digital Storage Oscilloscope 100MHz",
                    field="quantity",
                    severity="High",
                    issue="Hallucinated issue.",
                ),
                agent.RowException(
                    row_number=99,  # out-of-bounds hallucination
                    item_name="Ghost Item",
                    field="last_updated",
                    severity="Medium",
                    issue="Hallucinated row.",
                ),
            ],
            manager_status_note="Audit completed with verified anomalies.",
        )

        verified = agent.filter_and_verify_report(hallucinated_report, pre_audit)
        self.assertEqual(verified.total_rows, 50)
        self.assertEqual(verified.valid_rows, 42)
        self.assertEqual(verified.flagged_count, 8)
        self.assertEqual([exc.row_number for exc in verified.exceptions], [8])

    def test_audit_dataframe_with_mocked_llm_filters_hallucination(self) -> None:
        df = generate_data.build_inventory_dataframe()
        mock_report = agent.WorkflowReport(
            total_rows=50,
            valid_rows=42,
            flagged_count=8,
            exceptions=[
                agent.RowException(
                    row_number=14,
                    item_name="3D Printer Filament PLA 1kg Spool",
                    field="quantity",
                    severity="High",
                    issue="Negative quantity (-4).",
                ),
                agent.RowException(
                    row_number=77,
                    item_name="Fake Item",
                    field="item_id",
                    severity="High",
                    issue="Hallucinated row 77.",
                ),
            ],
            manager_status_note="Eight inventory records require correction.",
        )
        with patch("agent.generate_structured", return_value=mock_report):
            report, _ = agent.audit_dataframe(df)

        self.assertEqual([e.row_number for e in report.exceptions], [14])
        self.assertEqual(report.flagged_count, 8)


class TestLLMRetry(unittest.TestCase):
    def test_exponential_backoff_retries_503_up_to_4_attempts(self) -> None:
        fake_response = SimpleNamespace(
            parsed=agent.WorkflowReport(
                total_rows=1,
                valid_rows=1,
                flagged_count=0,
                exceptions=[],
                manager_status_note="All rows valid.",
            ),
            text=None,
        )
        fake_models = MagicMock()
        fake_models.generate_content.side_effect = [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            RuntimeError("503 UNAVAILABLE"),
            fake_response,
        ]
        fake_client = SimpleNamespace(models=fake_models)

        with (
            patch("shared.llm_client._load_api_key", return_value="dummy-key"),
            patch("shared.llm_client._create_client", return_value=fake_client),
            patch("shared.llm_client.time.sleep") as mock_sleep,
        ):
            result = llm_client.generate_structured(
                prompt="test",
                schema=agent.WorkflowReport,
                max_attempts=4,
            )

        self.assertEqual(result.total_rows, 1)
        self.assertEqual(fake_models.generate_content.call_count, 4)
        self.assertEqual([c.args[0] for c in mock_sleep.call_args_list], [2, 4, 8])


if __name__ == "__main__":
    unittest.main()

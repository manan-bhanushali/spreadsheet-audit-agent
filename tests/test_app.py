"""Streamlit AppTest verification for the executive Workflow Audit & Status Agent UI."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agent  # noqa: E402


class TestStreamlitApp(unittest.TestCase):
    def test_app_has_no_developer_or_eval_artifacts(self) -> None:
        source_text = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
        forbidden_tokens = ("eval_set.csv", "README.md", "developer", "accuracy")
        for token in forbidden_tokens:
            self.assertNotIn(token.lower(), source_text.lower())

    def test_load_sample_sheet_renders_kpis_table_and_note(self) -> None:
        mocked_report = agent.WorkflowReport(
            total_rows=50,
            valid_rows=42,
            flagged_count=8,
            exceptions=[
                agent.RowException(
                    row_number=8,
                    item_name="Raspberry Pi 5 8GB Lab Bundle",
                    field="item_id",
                    severity="High",
                    issue="Missing or blank item_id.",
                ),
                agent.RowException(
                    row_number=26,
                    item_name="Spectrum Analyzer Handheld 3GHz",
                    field="last_updated",
                    severity="Medium",
                    issue="Invalid last_updated date '2026-13-45'.",
                ),
            ],
            manager_status_note="42 of 50 inventory rows passed audit; 8 rows require remediation.",
        )

        with patch("agent.audit_spreadsheet", return_value=(mocked_report, None)):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            sample_btn = next(
                btn for btn in at.button if btn.label == "Load Sample Lab Inventory Sheet"
            )
            sample_btn.click().run()

        self.assertFalse(at.exception)
        self.assertTrue(len(at.dataframe) >= 1)
        self.assertTrue(len(at.expander) >= 1)
        self.assertEqual(at.expander[0].label, "View Structured JSON Output")


if __name__ == "__main__":
    unittest.main()

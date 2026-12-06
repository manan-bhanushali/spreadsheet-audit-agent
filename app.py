"""Executive Streamlit frontend for the Workflow Audit & Status Agent."""

from __future__ import annotations

import html
import io
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Workflow Audit & Status Agent", layout="wide")

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agent  # noqa: E402

SAMPLE_WORKBOOK_PATH = PROJECT_ROOT / "input_sheet.xlsx"


def _inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        /* Primary CTA: deep slate-blue SaaS accent */
        button[kind="primary"],
        [data-testid="baseButton-primary"] {
            background: linear-gradient(135deg, #0f172a 0%, #1e40af 100%) !important;
            border: 1px solid #1e3a8a !important;
            color: #ffffff !important;
            font-weight: 600 !important;
            border-radius: 8px !important;
            padding: 0.6rem 1.2rem !important;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.2) !important;
            transition: all 0.15s ease !important;
        }
        button[kind="primary"]:hover,
        [data-testid="baseButton-primary"]:hover {
            background: linear-gradient(135deg, #1e293b 0%, #1d4ed8 100%) !important;
            border-color: #1d4ed8 !important;
            box-shadow: 0 4px 12px rgba(30, 64, 175, 0.28) !important;
        }

        /* Hero header */
        .hero-wrap {
            padding: 0.25rem 0 1rem 0;
        }
        .hero-title {
            font-size: 2.05rem;
            font-weight: 750;
            letter-spacing: -0.025em;
            margin: 0 0 0.3rem 0;
            line-height: 1.15;
            color: #0f172a;
        }
        .hero-subtitle {
            font-size: 0.98rem;
            color: #475569;
            margin: 0;
            line-height: 1.5;
        }

        /* Minimal sidebar */
        .sidebar-brand {
            font-size: 1.15rem;
            font-weight: 750;
            letter-spacing: -0.015em;
            color: #0f172a;
            margin-bottom: 0.45rem;
        }
        .sidebar-desc {
            font-size: 0.88rem;
            color: #475569;
            line-height: 1.5;
            margin-bottom: 0.95rem;
        }
        .sidebar-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.42rem;
            padding: 0.36rem 0.78rem;
            border-radius: 999px;
            background: rgba(16, 185, 129, 0.12);
            border: 1px solid rgba(16, 185, 129, 0.36);
            color: #047857;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.015em;
        }

        /* Crisp KPI cards */
        .kpi-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3px solid #1e40af;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        }
        .kpi-card-clean {
            border-top-color: #059669;
        }
        .kpi-card-flagged {
            border-top-color: #dc2626;
        }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748b;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-size: 2rem;
            font-weight: 750;
            color: #0f172a;
            line-height: 1.1;
        }
        .kpi-sub {
            font-size: 0.8rem;
            color: #64748b;
            margin-top: 0.3rem;
        }

        /* Executive status note card */
        .status-note-card {
            background: linear-gradient(180deg, #f8fafc 0%, #ffffff 100%);
            border: 1px solid #cbd5e1;
            border-left: 4px solid #1e40af;
            border-radius: 12px;
            padding: 1.15rem 1.35rem;
            box-shadow: 0 6px 20px rgba(15, 23, 42, 0.05);
            margin-bottom: 0.85rem;
        }
        .status-note-label {
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #1e40af;
            margin-bottom: 0.45rem;
        }
        .status-note-body {
            font-size: 0.98rem;
            line-height: 1.65;
            color: #1e293b;
            margin: 0;
        }

        /* Section headings */
        .section-heading {
            font-size: 1.08rem;
            font-weight: 700;
            color: #0f172a;
            margin: 1.2rem 0 0.55rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand">Workflow Audit &amp; Status Agent</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="sidebar-desc">'
            "Audits operational spreadsheets, isolates data exceptions, and drafts executive status notes."
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="sidebar-badge">&#10003; Schema &amp; Error Guardrails Active</div>',
            unsafe_allow_html=True,
        )


def _highlight_exception_row(row: pd.Series) -> list[str]:
    severity = str(row.get("Severity", "")).strip()
    if severity == "High":
        bg = "background-color: #fef2f2; color: #991b1b; font-weight: 500;"
    elif severity == "Medium":
        bg = "background-color: #fffbeb; color: #92400e; font-weight: 500;"
    else:
        bg = ""
    return [bg] * len(row)


def _render_report(report: agent.WorkflowReport, source_name: str) -> None:
    st.caption(f"Active Audit Source: **{source_name}**")

    # 3 top KPI cards
    c1, c2, c3 = st.columns(3)
    clean_pct = (report.valid_rows / report.total_rows * 100) if report.total_rows else 0.0
    with c1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Total Rows Audited</div>
                <div class="kpi-value">{report.total_rows}</div>
                <div class="kpi-sub">1-based Excel row indexing active</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"""
            <div class="kpi-card kpi-card-clean">
                <div class="kpi-label">Clean Rows</div>
                <div class="kpi-value">{report.valid_rows}</div>
                <div class="kpi-sub">{clean_pct:.1f}% passed all validation checks</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        flagged_card_cls = "kpi-card kpi-card-flagged" if report.flagged_count > 0 else "kpi-card kpi-card-clean"
        st.markdown(
            f"""
            <div class="kpi-card {flagged_card_cls}">
                <div class="kpi-label">Exceptions Flagged</div>
                <div class="kpi-value">{report.flagged_count}</div>
                <div class="kpi-sub">{len(report.exceptions)} field-level issue(s) isolated</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Color-highlighted Flagged Exceptions Table
    st.markdown('<div class="section-heading">Flagged Exceptions</div>', unsafe_allow_html=True)
    if report.exceptions:
        exc_df = pd.DataFrame(
            [
                {
                    "Excel Row": exc.row_number,
                    "Item Name": exc.item_name,
                    "Field": exc.field,
                    "Severity": exc.severity,
                    "Issue": exc.issue,
                }
                for exc in report.exceptions
            ]
        )
        styled_df = exc_df.style.apply(_highlight_exception_row, axis=1)
        st.dataframe(
            styled_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Excel Row": st.column_config.NumberColumn("Excel Row", width="small", format="%d"),
                "Item Name": st.column_config.TextColumn("Item Name", width="medium"),
                "Field": st.column_config.TextColumn("Field", width="small"),
                "Severity": st.column_config.TextColumn("Severity", width="small"),
                "Issue": st.column_config.TextColumn("Issue", width="large"),
            },
        )
    else:
        st.success("All audited rows passed deterministic schema and data integrity checks.")

    # Polished Manager Status Note card + Download button
    st.markdown('<div class="section-heading">Executive Manager Status Note</div>', unsafe_allow_html=True)
    safe_note = html.escape(report.manager_status_note)
    st.markdown(
        f"""
        <div class="status-note-card">
            <div class="status-note-label">Executive Summary</div>
            <p class="status-note-body">{safe_note}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    report_txt = agent.format_status_report_text(report, source_name=source_name)
    st.download_button(
        label="Download Status Report (.txt)",
        data=report_txt.encode("utf-8"),
        file_name="workflow_status_report.txt",
        mime="text/plain",
        type="primary",
    )

    # Collapsible Structured JSON Output expander
    with st.expander("View Structured JSON Output", expanded=False):
        st.json(report.model_dump())


def main() -> None:
    _inject_custom_css()
    _render_sidebar()

    st.markdown(
        """
        <div class="hero-wrap">
            <h1 class="hero-title">Workflow Audit &amp; Status Agent</h1>
            <p class="hero-subtitle">
                Upload an operational inventory workbook or load the sample lab inventory sheet to isolate row-level exceptions and draft an executive status note.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_upload, col_sample = st.columns([2.2, 1], vertical_alignment="bottom")
    with col_upload:
        uploaded_file = st.file_uploader(
            "Upload Operational Spreadsheet (.xlsx)",
            type=["xlsx"],
            accept_multiple_files=False,
        )
    with col_sample:
        load_sample_clicked = st.button(
            "Load Sample Lab Inventory Sheet",
            type="primary",
            width="stretch",
        )

    if load_sample_clicked:
        if not SAMPLE_WORKBOOK_PATH.exists():
            st.error("Sample workbook `input_sheet.xlsx` was not found in the workspace.")
        else:
            with st.spinner("Auditing sample lab inventory workbook..."):
                try:
                    report, _ = agent.audit_spreadsheet(SAMPLE_WORKBOOK_PATH)
                    st.session_state["audit_report"] = report
                    st.session_state["audit_source_name"] = "input_sheet.xlsx"
                except Exception as exc:
                    st.error(f"Audit failed: {exc}")

    elif uploaded_file is not None:
        file_signature = f"{uploaded_file.name}:{uploaded_file.size}"
        if st.session_state.get("last_uploaded_sig") != file_signature:
            with st.spinner(f"Auditing {uploaded_file.name}..."):
                try:
                    buffer = io.BytesIO(uploaded_file.getvalue())
                    report, _ = agent.audit_spreadsheet(buffer)
                    st.session_state["audit_report"] = report
                    st.session_state["audit_source_name"] = uploaded_file.name
                    st.session_state["last_uploaded_sig"] = file_signature
                except Exception as exc:
                    st.error(f"Could not audit uploaded workbook: {exc}")

    active_report = st.session_state.get("audit_report")
    active_source = st.session_state.get("audit_source_name", "input_sheet.xlsx")
    if isinstance(active_report, agent.WorkflowReport):
        _render_report(active_report, active_source)
    else:
        st.info(
            "Upload an `.xlsx` spreadsheet or click **Load Sample Lab Inventory Sheet** to run an audit."
        )


if __name__ == "__main__":
    main()

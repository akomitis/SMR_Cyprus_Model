"""Shared CSS styling for the CySMR-Flex interface."""

from __future__ import annotations

import streamlit as st


def inject_global_styles() -> None:
    """Apply the global typography and card styling."""
    st.markdown(
        """
        <style>
        html, body, [class*="css"]  {
            font-family: Arial, Calibri, system-ui, sans-serif;
            line-height: 1.55;
            color: #17324D;
        }
        .stApp {
            background-color: #FFFFFF;
        }
        .page-title {
            font-size: 34px;
            font-weight: 700;
            color: #17324D;
            margin-bottom: 0.2rem;
        }
        .page-subtitle {
            font-size: 16px;
            color: #486581;
            margin-bottom: 1rem;
        }
        .section-header {
            font-size: 24px;
            font-weight: 700;
            color: #1F5A85;
            margin-top: 1rem;
            margin-bottom: 0.25rem;
        }
        .section-description {
            font-size: 15px;
            color: #52606D;
            margin-bottom: 0.8rem;
        }
        .ui-card, .info-box, .warning-box, .success-box, .kpi-card, .explanation-panel {
            background: #F5F7FA;
            border: 1px solid #D9E2EC;
            border-radius: 14px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.9rem;
        }
        .warning-box {
            border-left: 6px solid #C75B12;
        }
        .success-box {
            border-left: 6px solid #2E7D32;
        }
        .info-box {
            border-left: 6px solid #1F5A85;
        }
        .kpi-card {
            min-height: 120px;
        }
        .kpi-label {
            font-size: 14px;
            font-weight: 600;
            color: #486581;
        }
        .kpi-value {
            font-size: 28px;
            font-weight: 700;
            color: #17324D;
            margin-top: 0.3rem;
        }
        .small-note {
            font-size: 13px;
            color: #52606D;
        }
        .stDataFrame, .stTable {
            font-size: 13px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

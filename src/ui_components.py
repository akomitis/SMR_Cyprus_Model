"""Reusable Streamlit UI components."""

from __future__ import annotations

import streamlit as st


def render_page_title(title: str, subtitle: str | None = None) -> None:
    st.markdown(f"<div class='page-title'>{title}</div>", unsafe_allow_html=True)
    if subtitle:
        st.markdown(f"<div class='page-subtitle'>{subtitle}</div>", unsafe_allow_html=True)


def render_section_header(title: str, description: str | None = None) -> None:
    st.markdown(f"<div class='section-header'>{title}</div>", unsafe_allow_html=True)
    if description:
        st.markdown(f"<div class='section-description'>{description}</div>", unsafe_allow_html=True)


def render_info_box(title: str, body: str, icon: str | None = None) -> None:
    prefix = f"{icon} " if icon else ""
    st.markdown(f"<div class='info-box'><strong>{prefix}{title}</strong><br>{body}</div>", unsafe_allow_html=True)


def render_warning_box(title: str, body: str) -> None:
    st.markdown(f"<div class='warning-box'><strong>{title}</strong><br>{body}</div>", unsafe_allow_html=True)


def render_success_box(title: str, body: str) -> None:
    st.markdown(f"<div class='success-box'><strong>{title}</strong><br>{body}</div>", unsafe_allow_html=True)


def render_kpi_card(label: str, value: str, unit: str | None = None, help_text: str | None = None, color: str = "blue") -> None:
    unit_text = f" {unit}" if unit else ""
    help_html = f"<div class='small-note'>{help_text}</div>" if help_text else ""
    border_colors = {"blue": "#1F5A85", "green": "#2E7D32", "orange": "#C75B12", "purple": "#5B4BB7", "red": "#D32F2F"}
    border_color = border_colors.get(color, "#1F5A85")
    st.markdown(
        f"<div class='kpi-card' style='border-top: 4px solid {border_color};'><div class='kpi-label'>{label}</div><div class='kpi-value'>{value}{unit_text}</div>{help_html}</div>",
        unsafe_allow_html=True,
    )


def render_metric_row(metrics: list[dict]) -> None:
    cols = st.columns(len(metrics))
    for col, metric in zip(cols, metrics):
        with col:
            render_kpi_card(
                metric["label"],
                str(metric["value"]),
                metric.get("unit"),
                metric.get("help_text"),
                metric.get("color", "blue"),
            )


def render_explanation_panel(title: str, plain_language_text: str, technical_text: str | None = None) -> None:
    technical = f"<br><br><strong>Technical note:</strong> {technical_text}" if technical_text else ""
    st.markdown(
        f"<div class='explanation-panel'><strong>{title}</strong><br>{plain_language_text}{technical}</div>",
        unsafe_allow_html=True,
    )

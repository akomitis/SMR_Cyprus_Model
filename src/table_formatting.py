"""Human-readable formatting helpers for tables in the Streamlit UI and reports."""

from __future__ import annotations

import math

import pandas as pd

from .ui_labels import COLUMN_LABELS, KPI_LABELS

EXTRA_LABELS = {
    "difference_mwh": "Difference (MWh)",
    "difference_percent": "Difference (%)",
    "mean_difference_mw": "Average Balance Difference (MW)",
    "max_absolute_difference_mw": "Maximum Absolute Balance Difference (MW)",
    "annual_difference_mwh": "Annual Balance Difference (MWh)",
    "report_days": "Report Days",
    "first_date": "First Report Date",
    "last_date": "Last Report Date",
    "notes": "Notes",
    "comment": "Interpretation",
}


def humanize_column_name(col: str) -> str:
    if col in COLUMN_LABELS:
        return COLUMN_LABELS[col]
    if col in KPI_LABELS:
        return KPI_LABELS[col]
    if col in EXTRA_LABELS:
        return EXTRA_LABELS[col]
    return col.replace("_", " ").title()


def format_number(value, unit_type: str) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return "—"
    if unit_type == "percent":
        return f"{float(value):,.1f} %"
    if unit_type == "mw":
        return f"{float(value):,.1f}"
    if unit_type == "mwh":
        return f"{float(value):,.0f}"
    if unit_type == "gwh":
        return f"{float(value):,.2f}"
    if unit_type == "tonnes":
        return f"{float(value):,.0f}"
    if unit_type == "co2":
        return f"{float(value):,.0f}"
    if unit_type == "date":
        ts = pd.to_datetime(value, errors="coerce", dayfirst=True)
        return ts.strftime("%d/%m/%Y") if pd.notna(ts) else str(value)
    return str(value)


def _detect_unit_type(column: str) -> str:
    lowered = column.lower()
    if lowered in {"date", "first_date", "last_date", "max_daily_curtailment_date", "source_date"}:
        return "date"
    if "percent" in lowered or lowered.endswith("%"):
        return "percent"
    if "gwh" in lowered:
        return "gwh"
    if "mwh" in lowered:
        return "mwh"
    if "mw" in lowered:
        return "mw"
    if "tonnes" in lowered:
        return "tonnes"
    if "co2" in lowered:
        return "co2"
    return "text"


def format_dataframe_for_display(df: pd.DataFrame, table_type: str | None = None) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    formatted = df.copy()
    for column in formatted.columns:
        unit_type = _detect_unit_type(column)
        if unit_type == "text":
            if pd.api.types.is_datetime64_any_dtype(formatted[column]):
                formatted[column] = formatted[column].apply(lambda value: format_number(value, "date"))
            else:
                formatted[column] = formatted[column].where(formatted[column].notna(), "—")
        else:
            formatted[column] = formatted[column].apply(lambda value: format_number(value, unit_type))
    formatted = formatted.rename(columns={column: humanize_column_name(column) for column in formatted.columns})
    return formatted


def style_dataframe(df: pd.DataFrame, table_type: str | None = None):
    return df.style.set_properties(**{"font-size": "13px"}).hide(axis="index")

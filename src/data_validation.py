"""Validation routines for annual and secondary Cyprus operational datasets."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import EXPECTED_2025_ROWS_15MIN


@dataclass
class ResolutionInfo:
    """Detected timestep information."""

    label: str
    dt_hours: float
    irregular: bool


def detect_time_resolution(df: pd.DataFrame) -> ResolutionInfo:
    """Detect the dominant timestep in hours."""
    if "timestamp" not in df.columns or len(df) < 2:
        return ResolutionInfo("unknown", 1.0, True)
    deltas = df["timestamp"].sort_values().diff().dropna().dt.total_seconds() / 3600
    if deltas.empty:
        return ResolutionInfo("unknown", 1.0, True)
    mode_delta = float(deltas.mode().iloc[0])
    irregular = bool(deltas.round(6).nunique() > 1)
    if np.isclose(mode_delta, 0.25):
        return ResolutionInfo("15-min", 0.25, irregular)
    if np.isclose(mode_delta, 0.5):
        return ResolutionInfo("30-min", 0.5, irregular)
    if np.isclose(mode_delta, 1.0):
        return ResolutionInfo("hourly", 1.0, irregular)
    return ResolutionInfo("irregular", mode_delta, True)


def add_actual_dt_hours(df: pd.DataFrame) -> pd.DataFrame:
    """Add actual timestep duration per row to support irregular data energy calculations."""
    result = df.copy()
    if "timestamp_end" in result.columns and result["timestamp_end"].notna().any():
        dt = (pd.to_datetime(result["timestamp_end"]) - pd.to_datetime(result["timestamp"])).dt.total_seconds() / 3600
        result["dt_hours_actual"] = dt.ffill().bfill()
    else:
        resolution = detect_time_resolution(result)
        dt = result["timestamp"].shift(-1) - result["timestamp"]
        dt = dt.dt.total_seconds() / 3600
        result["dt_hours_actual"] = dt.fillna(resolution.dt_hours)
    result["dt_hours_actual"] = result["dt_hours_actual"].replace(0, np.nan).ffill().bfill().fillna(1.0)
    return result


def energy_from_power_series(df: pd.DataFrame, column: str) -> float:
    """Convert a power series to energy using actual or dominant timestep."""
    if column not in df.columns:
        return 0.0
    temp = add_actual_dt_hours(df)
    return float((temp[column].fillna(0) * temp["dt_hours_actual"]).sum())


def find_missing_timestamps(df: pd.DataFrame) -> pd.DatetimeIndex:
    """Find missing timestamps against the dominant resolution."""
    resolution = detect_time_resolution(df)
    if "timestamp" not in df.columns or len(df) < 2 or resolution.dt_hours <= 0:
        return pd.DatetimeIndex([])
    full_range = pd.date_range(
        start=df["timestamp"].min(),
        end=df["timestamp"].max(),
        freq=pd.to_timedelta(resolution.dt_hours, unit="h"),
    )
    return full_range.difference(pd.DatetimeIndex(df["timestamp"]))


def missing_periods_summary(df: pd.DataFrame, limit: int = 10) -> list[str]:
    """Summarize missing timestamps into readable strings."""
    missing = list(find_missing_timestamps(df))
    if not missing:
        return []
    return [str(ts) for ts in missing[:limit]]


def check_anomalies(df: pd.DataFrame) -> dict[str, object]:
    """Identify basic data anomalies."""
    numeric_columns = [col for col in ["load_mw", "pv_mw", "wind_mw", "conventional_mw"] if col in df.columns]
    negative_counts = {col: int((df[col] < 0).sum()) for col in numeric_columns}
    pv_above_load_large = int(((df.get("pv_mw", 0) - df.get("load_mw", 0)) > 50).sum()) if {"pv_mw", "load_mw"}.issubset(df.columns) else 0
    warnings: list[str] = []
    if any(count > 0 for count in negative_counts.values()):
        warnings.append("Negative values detected in one or more generation/load columns.")
    if pv_above_load_large > 0:
        warnings.append("PV exceeds load by more than 50 MW in at least one interval.")
    if "conventional_mw" not in df.columns:
        warnings.append("Measured conventional generation column is missing.")
    if len(find_missing_timestamps(df)) > 0:
        warnings.append("Missing timestamps detected in the cleaned dataset.")
    if int(df["timestamp"].duplicated().sum()) > 0:
        warnings.append("Duplicated timestamps remain after cleaning.")
    if len(df) < 35000:
        warnings.append("Annual dataset has fewer than 35,000 rows; verify completeness.")
    return {
        "negative_value_counts": negative_counts,
        "pv_exceeds_load_by_gt_50mw_count": pv_above_load_large,
        "warnings": warnings,
    }


def validation_summary(
    df: pd.DataFrame,
    *,
    file_type: str = "unknown",
    sheet_name: str | None = None,
    source_file: str | None = None,
) -> dict[str, object]:
    """Build a thesis-grade validation summary."""
    resolution = detect_time_resolution(df)
    summary: dict[str, object] = {
        "source_file": source_file,
        "file_type_detected": file_type,
        "sheet_used": sheet_name,
        "number_of_rows": int(len(df)),
        "expected_rows_2025_15min": EXPECTED_2025_ROWS_15MIN,
        "row_count_difference": int(len(df) - EXPECTED_2025_ROWS_15MIN),
        "time_resolution_detected": resolution.label,
        "dt_hours": resolution.dt_hours,
        "irregular_timestep": resolution.irregular,
        "date_range_start": df["timestamp"].min() if "timestamp" in df.columns and not df.empty else None,
        "date_range_end": df["timestamp"].max() if "timestamp" in df.columns and not df.empty else None,
        "duplicate_timestamps": int(df["timestamp"].duplicated().sum()) if "timestamp" in df.columns else None,
        "missing_timestamps": int(len(find_missing_timestamps(df))) if "timestamp" in df.columns else None,
        "missing_timestamp_examples": missing_periods_summary(df),
        "missing_values_by_column": df.isna().sum().to_dict(),
    }
    for column in ["load_mw", "pv_mw", "wind_mw", "conventional_mw"]:
        if column in df.columns:
            summary[f"{column}_min_mw"] = float(df[column].min())
            summary[f"{column}_max_mw"] = float(df[column].max())
            summary[f"{column}_mean_mw"] = float(df[column].mean())
            summary[f"{column}_energy_mwh"] = energy_from_power_series(df, column)
    if "load_mw" in df.columns:
        summary["peak_load_mw"] = float(df["load_mw"].max())
        summary["minimum_load_mw"] = float(df["load_mw"].min())
    if "pv_mw" in df.columns:
        summary["peak_pv_mw"] = float(df["pv_mw"].max())
    if "wind_mw" in df.columns:
        summary["peak_wind_mw"] = float(df["wind_mw"].max())
    if "conventional_mw" in df.columns:
        summary["peak_conventional_mw"] = float(df["conventional_mw"].max())
    summary.update(check_anomalies(df))
    return summary

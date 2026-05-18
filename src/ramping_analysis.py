"""Ramping analysis for baseline and simulated scenarios."""

from __future__ import annotations

import pandas as pd


def calculate_ramps(df: pd.DataFrame, column: str, dt_hours: float) -> pd.Series:
    """Calculate timestep ramps for a power series."""
    return df[column].fillna(0).diff().fillna(0)


def calculate_evening_ramps(df: pd.DataFrame, column: str = "residual_load_mw") -> pd.DataFrame:
    """Calculate daily evening ramps from 17:00 to 21:00 using nearest values within 15 minutes."""
    rows: list[dict[str, object]] = []
    temp = df.copy()
    temp["day"] = temp["timestamp"].dt.date
    for day, group in temp.groupby("day"):
        target_17 = pd.Timestamp(day) + pd.Timedelta(hours=17)
        target_21 = pd.Timestamp(day) + pd.Timedelta(hours=21)
        group = group.set_index("timestamp").sort_index()
        near_17 = group.index.to_series().sub(target_17).abs().idxmin() if not group.empty else None
        near_21 = group.index.to_series().sub(target_21).abs().idxmin() if not group.empty else None
        if near_17 is not None and near_21 is not None:
            if abs((near_17 - target_17).total_seconds()) <= 15 * 60 and abs((near_21 - target_21).total_seconds()) <= 15 * 60:
                rows.append({"day": day, "evening_ramp_mw": float(group.loc[near_21, column] - group.loc[near_17, column])})
    return pd.DataFrame(rows)


def calculate_ramping_kpis(df: pd.DataFrame, dt_hours: float) -> dict[str, float]:
    """Calculate ramping KPIs for residual, fossil, and SMR series."""
    residual_col = "residual_load_mw" if "residual_load_mw" in df.columns else "calculated_residual_mw"
    residual_ramp = calculate_ramps(df, residual_col, dt_hours) if residual_col in df.columns else pd.Series(dtype=float)
    fossil_ramp = calculate_ramps(df, "fossil_needed_mw", dt_hours) if "fossil_needed_mw" in df.columns else pd.Series(dtype=float)
    smr_ramp = calculate_ramps(df, "smr_mw", dt_hours) if "smr_mw" in df.columns else pd.Series(dtype=float)
    evening = calculate_evening_ramps(df, column=residual_col) if residual_col in df.columns else pd.DataFrame()
    ramp_limit = float(df["smr_ramp_limit_mw"].max()) if "smr_ramp_limit_mw" in df.columns else 0.0
    max_smr_ramp = float(smr_ramp.abs().max()) if not smr_ramp.empty else 0.0
    return {
        "max_upward_residual_ramp_mw": float(residual_ramp.max()) if not residual_ramp.empty else 0.0,
        "max_downward_residual_ramp_mw": float(residual_ramp.min()) if not residual_ramp.empty else 0.0,
        "max_upward_residual_ramp_mw_per_hour": float(residual_ramp.max() / dt_hours) if not residual_ramp.empty and dt_hours else 0.0,
        "max_downward_residual_ramp_mw_per_hour": float(residual_ramp.min() / dt_hours) if not residual_ramp.empty and dt_hours else 0.0,
        "average_absolute_ramp_mw": float(residual_ramp.abs().mean()) if not residual_ramp.empty else 0.0,
        "maximum_evening_ramp_mw": float(evening["evening_ramp_mw"].max()) if not evening.empty else 0.0,
        "fossil_ramp_requirement_mw": float(fossil_ramp.abs().max()) if not fossil_ramp.empty else 0.0,
        "maximum_smr_ramp_used_mw": max_smr_ramp,
        "smr_ramp_limit_utilisation_percent": 100 * max_smr_ramp / ramp_limit if ramp_limit else 0.0,
    }

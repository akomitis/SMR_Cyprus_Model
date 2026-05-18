"""Baseline analytics for the Cyprus annual operational dataset."""

from __future__ import annotations

import pandas as pd

from .data_validation import add_actual_dt_hours, energy_from_power_series
from .res_capacity import RESCapacityAssumptions, calculate_capacity_factors


def add_residual_load(df: pd.DataFrame) -> pd.DataFrame:
    """Add residual load to a dataset."""
    result = df.copy()
    result["residual_load_mw"] = result["load_mw"].fillna(0) - result["pv_mw"].fillna(0) - result["wind_mw"].fillna(0)
    if "conventional_mw" in result.columns:
        result["conventional_minus_residual_mw"] = result["conventional_mw"].fillna(0) - result["residual_load_mw"]
    return result


def add_energy_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add actual timestep and energy columns."""
    result = add_actual_dt_hours(df)
    for column in ["load_mw", "pv_mw", "wind_mw", "conventional_mw", "residual_load_mw", "smr_mw", "fossil_needed_mw", "curtailment_mw", "battery_charge_mw", "battery_discharge_mw"]:
        if column in result.columns:
            result[column.replace("_mw", "_mwh")] = result[column].fillna(0) * result["dt_hours_actual"]
    return result


def average_daily_profile(df: pd.DataFrame) -> pd.DataFrame:
    """Compute average daily profiles by hour fraction."""
    temp = add_residual_load(df)
    temp["hour_of_day"] = temp["timestamp"].dt.hour + temp["timestamp"].dt.minute / 60
    columns = [col for col in ["load_mw", "pv_mw", "wind_mw", "conventional_mw", "residual_load_mw"] if col in temp.columns]
    return temp.groupby("hour_of_day")[columns].mean().reset_index()


def duration_curve(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return descending duration curve."""
    values = df[column].fillna(0).sort_values(ascending=False).reset_index(drop=True)
    return pd.DataFrame({"rank": range(1, len(values) + 1), column: values})


def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly energy and peak statistics."""
    temp = add_energy_columns(add_residual_load(df))
    temp["month"] = temp["timestamp"].dt.to_period("M").astype(str)
    grouped = temp.groupby("month")
    summary = grouped.agg(
        peak_load_mw=("load_mw", "max"),
        minimum_residual_load_mw=("residual_load_mw", "min"),
    )
    for base_col in ["load", "pv", "wind", "conventional"]:
        energy_col = f"{base_col}_mwh"
        if energy_col in temp.columns:
            summary[f"{base_col}_mwh"] = grouped[energy_col].sum()
    if {"pv_mwh", "wind_mwh", "load_mwh"}.issubset(summary.columns):
        summary["res_share_percent"] = 100 * (summary["pv_mwh"] + summary["wind_mwh"]) / summary["load_mwh"]
    return summary.reset_index()


def daily_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily peaks and minima."""
    temp = add_residual_load(df).copy()
    temp["day"] = temp["timestamp"].dt.date
    grouped = temp.groupby("day")
    result = grouped.agg(
        daily_peak_load_mw=("load_mw", "max"),
        daily_minimum_load_mw=("load_mw", "min"),
        daily_peak_pv_mw=("pv_mw", "max"),
        daily_peak_residual_load_mw=("residual_load_mw", "max"),
        daily_minimum_residual_load_mw=("residual_load_mw", "min"),
    ).reset_index()
    return result


def evening_ramp_series(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate daily evening residual ramp from 17:00 to 21:00."""
    temp = add_residual_load(df)
    rows = []
    for day, group in temp.groupby(temp["timestamp"].dt.date):
        at_17 = group[(group["timestamp"].dt.hour == 17) & (group["timestamp"].dt.minute == 0)]["residual_load_mw"]
        at_21 = group[(group["timestamp"].dt.hour == 21) & (group["timestamp"].dt.minute == 0)]["residual_load_mw"]
        if not at_17.empty and not at_21.empty:
            rows.append({"day": day, "evening_residual_ramp_mw": float(at_21.iloc[0] - at_17.iloc[0])})
    return pd.DataFrame(rows)


def baseline_comparison(df: pd.DataFrame) -> pd.DataFrame:
    """Compare measured conventional generation against residual load when available."""
    temp = add_residual_load(df)
    if "conventional_mw" not in temp.columns:
        return pd.DataFrame()
    comparison = temp[["timestamp", "conventional_mw", "residual_load_mw", "conventional_minus_residual_mw"]].copy()
    return comparison


def calculate_baseline_kpis(df: pd.DataFrame) -> dict[str, float]:
    """Calculate annual baseline KPIs for Cyprus system characterization."""
    temp = add_residual_load(add_energy_columns(df))
    load_mwh = energy_from_power_series(temp, "load_mw")
    pv_mwh = energy_from_power_series(temp, "pv_mw")
    wind_mwh = energy_from_power_series(temp, "wind_mw")
    conventional_mwh = energy_from_power_series(temp, "conventional_mw") if "conventional_mw" in temp.columns else 0.0
    res_mwh = pv_mwh + wind_mwh
    kpis = {
        "total_load_mwh": load_mwh,
        "total_pv_mwh": pv_mwh,
        "total_wind_mwh": wind_mwh,
        "total_conventional_mwh": conventional_mwh,
        "res_share_of_load_percent": 100 * res_mwh / load_mwh if load_mwh else 0.0,
        "conventional_share_of_load_percent": 100 * conventional_mwh / load_mwh if load_mwh else 0.0,
        "peak_load_mw": float(temp["load_mw"].max()),
        "peak_pv_mw": float(temp["pv_mw"].max()),
        "peak_wind_mw": float(temp["wind_mw"].max()),
        "peak_conventional_mw": float(temp["conventional_mw"].max()) if "conventional_mw" in temp.columns else 0.0,
        "peak_residual_load_mw": float(temp["residual_load_mw"].max()),
        "minimum_residual_load_mw": float(temp["residual_load_mw"].min()),
    }
    ramp_df = evening_ramp_series(temp)
    kpis["average_evening_residual_ramp_mw"] = float(ramp_df["evening_residual_ramp_mw"].mean()) if not ramp_df.empty else 0.0
    return kpis


def baseline_capacity_factor_summary(
    df: pd.DataFrame,
    res_capacity_assumptions: RESCapacityAssumptions,
    curtailment_summary: dict | None = None,
) -> pd.DataFrame:
    """Return a display-ready one-row dataframe for annual RES capacity-factor context."""
    return pd.DataFrame(
        [calculate_capacity_factors(df, res_capacity_assumptions, curtailment_summary=curtailment_summary)]
    )

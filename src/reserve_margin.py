"""Simplified reserve margin indicators."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _as_series(value: object, index: pd.Index) -> pd.Series:
    """Return a one-dimensional numeric Series aligned to the provided index."""
    if isinstance(value, pd.DataFrame):
        if value.empty:
            return pd.Series(0.0, index=index)
        return pd.to_numeric(value.iloc[:, 0], errors="coerce").reindex(index).fillna(0.0)
    if isinstance(value, pd.Series):
        return pd.to_numeric(value, errors="coerce").reindex(index).fillna(0.0)
    if value is None:
        return pd.Series(0.0, index=index)
    return pd.Series(float(value), index=index)


def calculate_reserve_margin(
    df: pd.DataFrame,
    *,
    include_battery: bool = True,
    include_res: bool = False,
    conventional_available_mw: float | None = None,
    include_smr: bool = True,
) -> tuple[pd.DataFrame, dict[str, float | str]]:
    """Estimate reserve margin over time."""
    result = df.copy()
    available = pd.Series(0.0, index=result.index)
    if "available_conventional_mw" in result.columns:
        available += result["available_conventional_mw"].fillna(0)
    elif conventional_available_mw is not None:
        available += conventional_available_mw
    elif "conventional_mw" in result.columns:
        available += result["conventional_mw"].fillna(0)
    if include_smr and "available_smr_capacity_mw" in result.columns:
        available += result["available_smr_capacity_mw"].fillna(0)
    elif include_smr and "smr_mw" in result.columns:
        available += result["smr_mw"].fillna(0)
    if include_battery and "battery_soc_mwh" in result.columns and "battery_discharge_mw" in result.columns:
        battery_power = _as_series(result.get("battery_power_mw", result["battery_discharge_mw"]), result.index)
        available += pd.Series(
            np.where(result["battery_soc_mwh"].fillna(0) > 0, battery_power, 0.0),
            index=result.index,
        )
    if include_res:
        available += _as_series(result.get("pv_mw"), result.index) + _as_series(result.get("wind_mw"), result.index)
    result["reserve_margin_percent"] = 100 * (available - result["load_mw"].replace(0, pd.NA)) / result["load_mw"].replace(0, pd.NA)
    result["reserve_margin_percent"] = result["reserve_margin_percent"].fillna(0.0)
    summary = {
        "minimum_reserve_margin_percent": float(result["reserve_margin_percent"].min()),
        "average_reserve_margin_percent": float(result["reserve_margin_percent"].mean()),
        "timesteps_below_15_percent_reserve_margin": int((result["reserve_margin_percent"] < 15).sum()),
        "timesteps_negative_reserve_margin": int((result["reserve_margin_percent"] < 0).sum()),
        "peak_demand_reserve_margin_percent": float(result.loc[result["load_mw"].idxmax(), "reserve_margin_percent"]) if not result.empty else 0.0,
        "reserve_margin_warning": "This is a simplified adequacy indicator, not a formal capacity adequacy or reliability study.",
    }
    return result, summary

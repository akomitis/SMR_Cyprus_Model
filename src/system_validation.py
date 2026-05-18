"""System balance validation utilities for Cyprus operational data."""

from __future__ import annotations

import pandas as pd


def validate_system_balance(df: pd.DataFrame, dt_hours: float) -> tuple[pd.DataFrame, dict]:
    """Compare measured conventional generation against residual demand."""
    result = df.copy()
    result["calculated_residual_mw"] = result["load_mw"].fillna(0) - result["pv_mw"].fillna(0) - result["wind_mw"].fillna(0)
    conventional = result.get("conventional_mw", pd.Series(0.0, index=result.index)).fillna(0)
    result["conventional_balance_difference_mw"] = conventional - result["calculated_residual_mw"]
    result["conventional_balance_difference_abs_mw"] = result["conventional_balance_difference_mw"].abs()
    result["conventional_balance_difference_percent"] = (
        100 * result["conventional_balance_difference_mw"] / result["load_mw"].replace(0, pd.NA)
    ).fillna(0.0)
    mean_load = float(result["load_mw"].mean()) if "load_mw" in result.columns else 0.0
    mean_abs = float(result["conventional_balance_difference_abs_mw"].mean())
    threshold_ratio = mean_abs / mean_load if mean_load else 0.0
    if threshold_ratio < 0.02:
        status = "Good"
    elif threshold_ratio <= 0.05:
        status = "Warning"
    else:
        status = "Review Required"
    summary = {
        "mean_difference_mw": float(result["conventional_balance_difference_mw"].mean()),
        "mean_absolute_difference_mw": mean_abs,
        "max_absolute_difference_mw": float(result["conventional_balance_difference_abs_mw"].max()),
        "annual_difference_mwh": float((result["conventional_balance_difference_mw"] * dt_hours).sum()),
        "annual_absolute_difference_mwh": float((result["conventional_balance_difference_abs_mw"] * dt_hours).sum()),
        "mean_difference_percent": float(result["conventional_balance_difference_percent"].mean()),
        "max_absolute_difference_percent": float(result["conventional_balance_difference_percent"].abs().max()),
        "validation_status": status,
        "explanation": (
            "This validation checks whether measured conventional generation approximately equals electricity demand minus PV and wind. "
            "A small difference may occur due to system losses, rounding, biomass, imports or exports, auxiliary consumption, or reporting differences."
        ),
    }
    return result, summary

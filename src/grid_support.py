"""Screening-level grid support indicators for synchronous-equivalent support."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def calculate_synchronous_support(
    df: pd.DataFrame,
    *,
    battery_enabled: bool = False,
    battery_power_mw: float = 0.0,
    battery_inverter_mode: str = "energy_only",
    grid_support_reserve_fraction: float = 0.20,
    grid_forming_support_fraction: float = 0.50,
    black_start_capable: bool = False,
    synthetic_inertia_enabled: bool = False,
    support_share_threshold_percent: float = 25.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Estimate screening-level synchronous-equivalent support over time.

    This does not calculate inertia or dynamic frequency response. It provides
    a simplified indicator based on synchronous generation plus an optional BESS
    contribution when the inverter mode is set to grid support or grid forming.
    """
    result = df.copy()
    conventional = pd.to_numeric(result.get("conventional_mw", 0.0), errors="coerce").fillna(0.0)
    smr = pd.to_numeric(result.get("smr_mw", 0.0), errors="coerce").fillna(0.0)
    load = pd.to_numeric(result.get("load_mw", 0.0), errors="coerce").replace(0, pd.NA)

    bess_support = pd.Series(0.0, index=result.index)
    ffr_capacity = 0.0
    if battery_enabled and battery_power_mw > 0:
        if battery_inverter_mode == "grid_support":
            bess_support = pd.Series(battery_power_mw * grid_support_reserve_fraction, index=result.index)
            ffr_capacity = battery_power_mw * grid_support_reserve_fraction
        elif battery_inverter_mode == "grid_forming":
            bess_support = pd.Series(battery_power_mw * grid_forming_support_fraction, index=result.index)
            ffr_capacity = battery_power_mw * grid_forming_support_fraction

    result["bess_synchronous_equivalent_mw"] = bess_support
    result["synchronous_support_mw"] = conventional + smr + bess_support
    result["synchronous_support_share_percent"] = (
        100 * result["synchronous_support_mw"] / load
    ).fillna(0.0)

    summary = {
        "battery_power_available_for_grid_support_mw": float(bess_support.max()) if battery_enabled else 0.0,
        "fast_frequency_response_capacity_mw": float(ffr_capacity),
        "grid_forming_support_enabled": battery_inverter_mode == "grid_forming" and battery_enabled,
        "black_start_capable": bool(black_start_capable and battery_enabled and battery_inverter_mode == "grid_forming"),
        "synchronous_equivalent_bess_support_mw": float(bess_support.max()) if battery_enabled else 0.0,
        "minimum_synchronous_support_share_percent": float(result["synchronous_support_share_percent"].min()) if not result.empty else 0.0,
        "average_synchronous_support_share_percent": float(result["synchronous_support_share_percent"].mean()) if not result.empty else 0.0,
        "timesteps_below_synchronous_support_threshold": int((result["synchronous_support_share_percent"] < support_share_threshold_percent).sum()),
        "synchronous_support_threshold_percent": float(support_share_threshold_percent),
        "synthetic_inertia_enabled": bool(synthetic_inertia_enabled and battery_enabled and battery_inverter_mode == "grid_forming"),
        "synchronous_support_warning": "This is not a dynamic inertia calculation. It is a screening-level indicator.",
    }
    return result, summary

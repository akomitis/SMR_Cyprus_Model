"""Simple contingency indicators for island system discussion."""

from __future__ import annotations

import pandas as pd


def calculate_contingency_kpis(df: pd.DataFrame, smr_config, tech_table: pd.DataFrame | None = None) -> dict[str, float | str]:
    """Estimate simple N-1 style contingency indicators."""
    peak_load = float(df["load_mw"].max()) if "load_mw" in df.columns else 0.0
    min_load = float(df["load_mw"].min()) if "load_mw" in df.columns else 0.0
    largest_smr = float(smr_config.module_mw)
    largest_fossil = 0.0
    if tech_table is not None and not tech_table.empty:
        capacity_col = "available_capacity_mw" if "available_capacity_mw" in tech_table.columns else "capacity_mw"
        largest_fossil = float(tech_table[capacity_col].fillna(0).max())
    largest_total = max(largest_smr, largest_fossil)
    return {
        "largest_smr_contingency_mw": largest_smr,
        "largest_smr_contingency_percent_of_peak_load": 100 * largest_smr / peak_load if peak_load else 0.0,
        "largest_smr_contingency_percent_of_min_load": 100 * largest_smr / min_load if min_load else 0.0,
        "largest_total_contingency_mw": largest_total,
        "contingency_comment": "For island grids, unit size matters. A smaller modular unit can reduce the impact of a single generator trip compared with one large unit.",
    }

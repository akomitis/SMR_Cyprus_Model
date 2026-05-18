"""SMR availability and outage modelling."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class AvailabilityConfig:
    mode: str = "none"
    availability_factor: float = 0.95
    outage_days_per_module: int = 18
    stagger_outages: bool = True


def generate_staggered_outage_schedule(index: pd.Index, modules: int, outage_days_per_module: int) -> pd.DataFrame:
    """Generate a simple staggered outage schedule by module."""
    if len(index) == 0:
        return pd.DataFrame(index=index)
    timestamps = pd.DatetimeIndex(index)
    steps_per_day = max(int(round(24 / ((timestamps[1] - timestamps[0]).total_seconds() / 3600))) if len(timestamps) > 1 else 1, 1)
    outage_steps = outage_days_per_module * steps_per_day
    schedule = pd.DataFrame(index=timestamps)
    spacing = max(len(timestamps) // max(modules, 1), 1)
    for module in range(modules):
        column = f"module_{module + 1}_available"
        schedule[column] = 1
        start = module * spacing
        end = min(start + outage_steps, len(timestamps))
        schedule.iloc[start:end, schedule.columns.get_loc(column)] = 0
    return schedule


def apply_smr_availability(df: pd.DataFrame, smr_config, availability_config: AvailabilityConfig) -> pd.DataFrame:
    """Apply availability assumptions to derive available SMR modules and capacity."""
    result = df.copy()
    modules = int(smr_config.modules)
    if availability_config.mode == "none":
        result["available_smr_modules"] = modules
        result["available_smr_capacity_mw"] = modules * smr_config.module_mw
        result["smr_outage_flag"] = 0
        return result
    if availability_config.mode == "factor":
        result["available_smr_modules"] = modules * availability_config.availability_factor
        result["available_smr_capacity_mw"] = smr_config.max_capacity_mw() * availability_config.availability_factor
        result["smr_outage_flag"] = (availability_config.availability_factor < 1.0).astype(int) if isinstance(availability_config.availability_factor, pd.Series) else int(availability_config.availability_factor < 1.0)
        return result
    schedule = generate_staggered_outage_schedule(pd.DatetimeIndex(result["timestamp"]), modules, availability_config.outage_days_per_module)
    available_counts = schedule.sum(axis=1)
    result["available_smr_modules"] = available_counts.to_numpy()
    result["available_smr_capacity_mw"] = result["available_smr_modules"] * smr_config.module_mw
    result["smr_outage_flag"] = (result["available_smr_modules"] < modules).astype(int)
    return result

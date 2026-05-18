"""Optional flexible demand extension for desalination, hydrogen, or generic loads."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class FlexibleDemandConfig:
    enabled: bool = False
    demand_type: str = "generic"
    capacity_mw: float = 0.0
    minimum_operating_power_mw: float = 0.0
    priority: str = "after_battery"
    desalination_kwh_per_m3: float = 4.0
    electrolysis_kwh_per_kg_h2: float = 52.0


def dispatch_flexible_demand(balance_series: pd.Series, config: FlexibleDemandConfig, dt_hours: float) -> pd.DataFrame:
    """Use surplus electricity for optional flexible demand."""
    if not config.enabled or config.capacity_mw <= 0:
        return pd.DataFrame(
            {
                "flexible_demand_mw": 0.0,
                "flexible_demand_mwh": 0.0,
                "desalinated_water_m3": 0.0,
                "hydrogen_kg": 0.0,
            },
            index=balance_series.index,
        )
    flexible = []
    for balance in balance_series.fillna(0).to_numpy():
        if balance > 0:
            used = min(balance, config.capacity_mw)
            if used < config.minimum_operating_power_mw:
                used = 0.0
        else:
            used = 0.0
        flexible.append(used)
    flexible_series = pd.Series(flexible, index=balance_series.index, name="flexible_demand_mw")
    flexible_mwh = flexible_series * dt_hours
    desalinated = flexible_mwh * 1000 / config.desalination_kwh_per_m3 if config.demand_type == "desalination" else 0.0
    hydrogen = flexible_mwh * 1000 / config.electrolysis_kwh_per_kg_h2 if config.demand_type == "hydrogen" else 0.0
    return pd.DataFrame(
        {
            "flexible_demand_mw": flexible_series,
            "flexible_demand_mwh": flexible_mwh,
            "desalinated_water_m3": desalinated,
            "hydrogen_kg": hydrogen,
        },
        index=balance_series.index,
    )

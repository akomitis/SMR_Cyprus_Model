"""Battery dispatch model."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class BatteryConfig:
    power_mw: float = 100.0
    energy_mwh: float = 400.0
    round_trip_efficiency: float = 0.90
    initial_soc_fraction: float = 0.50
    min_soc_fraction: float = 0.05
    max_soc_fraction: float = 0.95

    @property
    def eta_charge(self) -> float:
        return float(np.sqrt(self.round_trip_efficiency))

    @property
    def eta_discharge(self) -> float:
        return float(np.sqrt(self.round_trip_efficiency))


@dataclass
class BatteryState:
    soc_mwh: float


def dispatch_battery(balance_series: pd.Series, config: BatteryConfig, dt_hours: float) -> pd.DataFrame:
    """Dispatch a battery against a pre-battery system balance."""
    min_soc = config.energy_mwh * config.min_soc_fraction
    max_soc = config.energy_mwh * config.max_soc_fraction
    soc = config.energy_mwh * config.initial_soc_fraction
    charge = []
    discharge = []
    soc_trace = []
    for balance in balance_series.fillna(0).to_numpy():
        charge_mw = 0.0
        discharge_mw = 0.0
        if balance > 0:
            available_soc_space_mwh = max_soc - soc
            max_charge_by_soc_mw = available_soc_space_mwh / (config.eta_charge * dt_hours) if dt_hours > 0 else 0
            charge_mw = min(balance, config.power_mw, max_charge_by_soc_mw)
            soc += charge_mw * dt_hours * config.eta_charge
        elif balance < 0:
            available_discharge_mwh = soc - min_soc
            max_discharge_by_soc_mw = available_discharge_mwh * config.eta_discharge / dt_hours if dt_hours > 0 else 0
            discharge_mw = min(-balance, config.power_mw, max_discharge_by_soc_mw)
            soc -= discharge_mw * dt_hours / config.eta_discharge
        charge.append(charge_mw)
        discharge.append(discharge_mw)
        soc_trace.append(soc)
    return pd.DataFrame(
        {
            "battery_charge_mw": charge,
            "battery_discharge_mw": discharge,
            "battery_soc_mwh": soc_trace,
            "battery_soc_fraction": np.array(soc_trace) / config.energy_mwh if config.energy_mwh else 0,
        },
        index=balance_series.index,
    )

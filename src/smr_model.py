"""SMR configuration and dispatch logic."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class SMRConfig:
    """Configuration for a NuScale-type modular SMR plant."""

    module_mw: float = 77.0
    modules: int = 4
    min_output_fraction: float = 0.30
    ramp_rate_fraction_per_hour: float = 0.20
    allow_module_shutdown: bool = False
    annual_derating_factor: float = 1.0

    def max_capacity_mw(self) -> float:
        return self.module_mw * self.modules * self.annual_derating_factor

    def min_output_mw(self) -> float:
        return self.max_capacity_mw() * self.min_output_fraction

    def ramp_limit_mw(self, dt_hours: float) -> float:
        return self.max_capacity_mw() * self.ramp_rate_fraction_per_hour * dt_hours

    def dispatch_baseload(self, index_or_n_steps, available_capacity_series: pd.Series | None = None) -> np.ndarray:
        n_steps = len(index_or_n_steps) if not isinstance(index_or_n_steps, int) else index_or_n_steps
        if available_capacity_series is None:
            return np.full(n_steps, self.max_capacity_mw(), dtype=float)
        return available_capacity_series.fillna(0).to_numpy(dtype=float)

    def dispatch_load_following(self, net_load_series: pd.Series, dt_hours: float, available_capacity_series: pd.Series | None = None) -> pd.Series:
        """Dispatch the SMR against net load with min/max and ramp constraints."""
        max_capacity = self.max_capacity_mw()
        ramp_limit = self.ramp_limit_mw(dt_hours)
        output = np.zeros(len(net_load_series), dtype=float)
        initial_min = self.min_output_fraction * (available_capacity_series.iloc[0] if available_capacity_series is not None else max_capacity)
        previous = initial_min
        for idx, net_load in enumerate(net_load_series.fillna(0).to_numpy()):
            current_max = float(available_capacity_series.iloc[idx]) if available_capacity_series is not None else max_capacity
            base_min = current_max * self.min_output_fraction if current_max > 0 else 0.0
            desired = float(np.clip(net_load, base_min, current_max))
            if self.allow_module_shutdown and net_load < base_min and current_max > 0:
                active_modules = int(np.ceil(max(net_load, 0) / self.module_mw))
                active_modules = min(max(active_modules, 0), self.modules)
                if active_modules == 0:
                    desired = 0.0
                else:
                    reduced_max = active_modules * self.module_mw * self.annual_derating_factor
                    reduced_min = reduced_max * self.min_output_fraction
                    desired = float(np.clip(net_load, reduced_min, reduced_max))
            lower = max(0.0, previous - ramp_limit)
            upper = previous + ramp_limit
            dispatched = float(np.clip(desired, lower, upper))
            output[idx] = min(dispatched, current_max)
            previous = output[idx]
        return pd.Series(output, index=net_load_series.index, name="smr_mw")

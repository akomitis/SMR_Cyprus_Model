"""Scenario stress-test controls and sensitivity execution."""

from __future__ import annotations

from itertools import product
from typing import Any

import pandas as pd

from .battery_model import BatteryConfig
from .dispatch_engine import run_all_scenarios
from .smr_model import SMRConfig


def apply_multipliers(df: pd.DataFrame, load_mult: float, pv_mult: float, wind_mult: float) -> pd.DataFrame:
    """Apply load, PV, and wind stress-test multipliers."""
    result = df.copy()
    result["load_mw"] = result["load_mw"] * load_mult
    result["pv_mw"] = result["pv_mw"] * pv_mult
    result["wind_mw"] = result["wind_mw"] * wind_mult
    stress = (load_mult, pv_mult, wind_mult) != (1.0, 1.0, 1.0)
    result["stress_test_applied"] = stress
    result["stress_test_label"] = (
        f"Simulated future RES stress-test, not measured historical operation. "
        f"load x{load_mult:.2f}, pv x{pv_mult:.2f}, wind x{wind_mult:.2f}"
    )
    return result


def run_sensitivity_grid(
    df: pd.DataFrame,
    grid_config: dict[str, Any],
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None,
) -> pd.DataFrame:
    """Run the required sensitivity matrix over SMR and PV assumptions."""
    results: list[dict[str, Any]] = []
    for modules, min_fraction, ramp_rate, battery_case, pv_multiplier in product(
        grid_config["modules"],
        grid_config["min_output_fractions"],
        grid_config["ramp_rates"],
        grid_config["battery_sizes"],
        grid_config["pv_multipliers"],
    ):
        stress_df = apply_multipliers(
            df,
            load_mult=grid_config.get("load_multiplier", 1.0),
            pv_mult=pv_multiplier,
            wind_mult=grid_config.get("wind_multiplier", 1.0),
        )
        smr_config = SMRConfig(
            module_mw=float(grid_config.get("module_mw", 77.0)),
            modules=int(modules),
            min_output_fraction=float(min_fraction),
            ramp_rate_fraction_per_hour=float(ramp_rate),
            allow_module_shutdown=bool(grid_config.get("allow_module_shutdown", False)),
        )
        battery_config = BatteryConfig(
            power_mw=float(battery_case["power_mw"]),
            energy_mwh=float(battery_case["energy_mwh"]),
            round_trip_efficiency=float(grid_config.get("round_trip_efficiency", 0.90)),
            initial_soc_fraction=float(grid_config.get("initial_soc_fraction", 0.50)),
            min_soc_fraction=float(grid_config.get("min_soc_fraction", 0.05)),
            max_soc_fraction=float(grid_config.get("max_soc_fraction", 0.95)),
        )
        scenario_key = "S4" if battery_config.energy_mwh > 0 else "S3"
        run = run_all_scenarios(
            stress_df,
            ["S1", scenario_key],
            smr_config,
            battery_config,
            fossil_mode,
            fossil_assumptions,
            tech_table,
            availability_config=grid_config.get("availability_config"),
            flexible_config=grid_config.get("flexible_config"),
            reserve_options=grid_config.get("reserve_options"),
            cost_config=grid_config.get("cost_config"),
            score_weights=grid_config.get("score_weights"),
        )
        selected = run["summary_df"].iloc[-1].to_dict()
        selected.update(
            {
                "modules": modules,
                "min_output_fraction": min_fraction,
                "ramp_rate_fraction_per_hour": ramp_rate,
                "battery_power_mw": battery_case["power_mw"],
                "battery_energy_mwh": battery_case["energy_mwh"],
                "pv_multiplier": pv_multiplier,
                "availability_factor": getattr(grid_config.get("availability_config"), "availability_factor", 1.0),
                "outage_days_per_module": getattr(grid_config.get("availability_config"), "outage_days_per_module", 0),
            }
        )
        results.append(selected)
    return pd.DataFrame(results)

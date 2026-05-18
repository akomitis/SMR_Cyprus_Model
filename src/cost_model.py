"""Indicative operational and carbon cost context."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class CostConfig:
    enabled: bool = False
    fuel_cost_eur_per_tonne_hfo: float = 0.0
    fuel_cost_eur_per_tonne_diesel: float = 0.0
    fuel_cost_eur_per_mwh_gas_fuel: float = 0.0
    carbon_price_eur_per_tco2: float = 80.0
    value_of_curtailment_eur_per_mwh: float = 0.0


def calculate_costs(summary_df: pd.DataFrame, cost_config: CostConfig) -> pd.DataFrame:
    """Calculate indicative fuel and carbon cost context."""
    result = summary_df.copy()
    if not cost_config.enabled:
        for col in [
            "estimated_fuel_cost_eur",
            "estimated_carbon_cost_eur",
            "avoided_fuel_cost_vs_S1_eur",
            "avoided_carbon_cost_vs_S1_eur",
            "indicative_total_operational_saving_vs_S1_eur",
        ]:
            result[col] = 0.0
        return result
    generic_fuel_cost = max(cost_config.fuel_cost_eur_per_tonne_hfo, cost_config.fuel_cost_eur_per_tonne_diesel, 0.0)
    result["estimated_fuel_cost_eur"] = result.get("total_fuel_mass_tonnes", 0).fillna(0) * generic_fuel_cost
    result["estimated_carbon_cost_eur"] = result.get("total_co2_tonnes", 0).fillna(0) * cost_config.carbon_price_eur_per_tco2
    s1 = result[result["scenario"].astype(str).str.contains("S1")]
    if not s1.empty:
        s1_fuel = float(s1.iloc[0]["estimated_fuel_cost_eur"])
        s1_carbon = float(s1.iloc[0]["estimated_carbon_cost_eur"])
        result["avoided_fuel_cost_vs_S1_eur"] = s1_fuel - result["estimated_fuel_cost_eur"]
        result["avoided_carbon_cost_vs_S1_eur"] = s1_carbon - result["estimated_carbon_cost_eur"]
    else:
        result["avoided_fuel_cost_vs_S1_eur"] = 0.0
        result["avoided_carbon_cost_vs_S1_eur"] = 0.0
    result["indicative_total_operational_saving_vs_S1_eur"] = result["avoided_fuel_cost_vs_S1_eur"] + result["avoided_carbon_cost_vs_S1_eur"]
    return result

import pandas as pd

from src.cost_model import CostConfig, calculate_costs


def test_carbon_and_fuel_costs_are_calculated():
    df = pd.DataFrame(
        {
            "scenario": ["S1 RES + Fossil Reference", "S4 Load-Following SMR + Battery"],
            "total_fuel_mass_tonnes": [100.0, 80.0],
            "total_co2_tonnes": [200.0, 150.0],
        }
    )
    config = CostConfig(enabled=True, fuel_cost_eur_per_tonne_hfo=500.0, carbon_price_eur_per_tco2=80.0)
    result = calculate_costs(df, config)
    assert result.loc[0, "estimated_fuel_cost_eur"] == 50000.0
    assert result.loc[0, "estimated_carbon_cost_eur"] == 16000.0


def test_savings_vs_reference_are_calculated():
    df = pd.DataFrame(
        {
            "scenario": ["S1 RES + Fossil Reference", "S4 Load-Following SMR + Battery"],
            "total_fuel_mass_tonnes": [100.0, 80.0],
            "total_co2_tonnes": [200.0, 150.0],
        }
    )
    config = CostConfig(enabled=True, fuel_cost_eur_per_tonne_hfo=500.0, carbon_price_eur_per_tco2=80.0)
    result = calculate_costs(df, config)
    assert result.loc[1, "avoided_fuel_cost_vs_S1_eur"] > 0.0
    assert result.loc[1, "avoided_carbon_cost_vs_S1_eur"] > 0.0

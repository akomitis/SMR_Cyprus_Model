import pandas as pd

from src.fossil_model import calculate_average_fossil, calculate_fuel_mass


def test_average_fossil_fuel_energy():
    series = pd.Series([100.0])
    result = calculate_average_fossil(series, dt_hours=1.0, efficiency=0.4, ef=250, lhv_mj_per_kg=40.4)
    assert result.loc[0, "fuel_energy_mwh"] == 250.0


def test_average_fossil_co2():
    series = pd.Series([100.0])
    result = calculate_average_fossil(series, dt_hours=1.0, efficiency=0.5, ef=200, lhv_mj_per_kg=40.4)
    assert result.loc[0, "co2_tonnes"] == 40.0


def test_fuel_mass_calculation():
    assert round(float(calculate_fuel_mass(100.0, 40.4)), 6) == round((100.0 * 3600 / 40.4) / 1000, 6)

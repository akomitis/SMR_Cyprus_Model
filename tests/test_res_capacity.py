import math

import pandas as pd

from src.res_capacity import (
    RESCapacityAssumptions,
    calculate_capacity_factors,
    capacity_assumptions_to_dataframe,
)


def _sample_production_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=4, freq="15min"),
            "pv_mw": [100.0, 100.0, 100.0, 100.0],
            "wind_mw": [50.0, 50.0, 50.0, 50.0],
        }
    )


def test_total_installed_wind_is_combined():
    assumptions = RESCapacityAssumptions(installed_wind_distribution_mw=2.4, installed_wind_transmission_mw=155.1)
    assert assumptions.total_installed_wind_mw == 157.5


def test_total_known_installed_res_is_combined():
    assumptions = RESCapacityAssumptions()
    assert assumptions.total_known_installed_res_mw == 1098.6


def test_accepted_pv_capacity_factor_is_calculated():
    assumptions = RESCapacityAssumptions(installed_pv_distribution_mw=100.0)
    summary = calculate_capacity_factors(_sample_production_df(), assumptions)
    expected_generation = 100.0
    expected_cf = expected_generation / (100.0 * 8760.0) * 100
    assert math.isclose(summary["accepted_pv_generation_mwh"], expected_generation)
    assert math.isclose(summary["accepted_pv_capacity_factor_percent"], expected_cf)


def test_available_pv_capacity_factor_uses_official_curtailment():
    assumptions = RESCapacityAssumptions(installed_pv_distribution_mw=100.0)
    summary = calculate_capacity_factors(
        _sample_production_df(),
        assumptions,
        curtailment_summary={"official_curtailed_res_pv_mwh": 50.0},
    )
    expected_available = 150.0
    expected_cf = expected_available / (100.0 * 8760.0) * 100
    assert math.isclose(summary["estimated_available_pv_generation_mwh"], expected_available)
    assert math.isclose(summary["estimated_available_pv_capacity_factor_percent"], expected_cf)


def test_official_curtailment_rate_is_calculated():
    assumptions = RESCapacityAssumptions(installed_pv_distribution_mw=100.0)
    summary = calculate_capacity_factors(
        _sample_production_df(),
        assumptions,
        curtailment_summary={"official_curtailed_res_pv_mwh": 50.0},
    )
    assert math.isclose(summary["official_res_pv_curtailment_rate_percent"], (50.0 / 150.0) * 100)


def test_missing_curtailment_summary_is_handled_gracefully():
    assumptions = RESCapacityAssumptions(installed_pv_distribution_mw=100.0)
    summary = calculate_capacity_factors(_sample_production_df(), assumptions, curtailment_summary=None)
    assert math.isnan(summary["estimated_available_pv_generation_mwh"])
    assert "Official curtailment data are not loaded" in summary["notes"]


def test_capacity_assumptions_convert_to_dataframe():
    assumptions = RESCapacityAssumptions()
    df = capacity_assumptions_to_dataframe(assumptions)
    assert "installed_pv_distribution_mw" in df.columns
    assert df.loc[0, "total_installed_wind_mw"] == 157.5

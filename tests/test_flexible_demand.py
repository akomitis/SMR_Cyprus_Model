import pandas as pd

from src.flexible_demand import FlexibleDemandConfig, dispatch_flexible_demand


def test_surplus_is_sent_to_flexible_demand():
    balance = pd.Series([30.0, -10.0, 50.0])
    config = FlexibleDemandConfig(enabled=True, demand_type="generic", capacity_mw=40.0, minimum_operating_power_mw=5.0)
    result = dispatch_flexible_demand(balance, config, dt_hours=1.0)
    assert result["flexible_demand_mw"].tolist() == [30.0, 0.0, 40.0]


def test_desalination_conversion_is_calculated():
    balance = pd.Series([20.0])
    config = FlexibleDemandConfig(enabled=True, demand_type="desalination", capacity_mw=25.0, desalination_kwh_per_m3=4.0)
    result = dispatch_flexible_demand(balance, config, dt_hours=1.0)
    assert result.loc[0, "desalinated_water_m3"] == 5000.0


def test_hydrogen_conversion_is_calculated():
    balance = pd.Series([52.0])
    config = FlexibleDemandConfig(enabled=True, demand_type="hydrogen", capacity_mw=60.0, electrolysis_kwh_per_kg_h2=52.0)
    result = dispatch_flexible_demand(balance, config, dt_hours=1.0)
    assert result.loc[0, "hydrogen_kg"] == 1000.0

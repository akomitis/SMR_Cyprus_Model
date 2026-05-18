import pandas as pd

from src.reserve_margin import calculate_reserve_margin


def test_reserve_margin_calculation_works():
    df = pd.DataFrame(
        {
            "load_mw": [100.0, 200.0],
            "available_conventional_mw": [150.0, 220.0],
            "available_smr_capacity_mw": [20.0, 20.0],
            "battery_soc_mwh": [10.0, 0.0],
            "battery_discharge_mw": [0.0, 0.0],
            "battery_power_mw": [50.0, 50.0],
        }
    )
    detailed, summary = calculate_reserve_margin(df, include_battery=True, include_res=False, include_smr=True)
    assert "reserve_margin_percent" in detailed.columns
    assert summary["minimum_reserve_margin_percent"] <= summary["average_reserve_margin_percent"]

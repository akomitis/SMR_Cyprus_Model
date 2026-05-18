import pandas as pd

from src.grid_support import calculate_synchronous_support


def test_grid_forming_bess_support_is_included_only_when_selected():
    df = pd.DataFrame(
        {
            "load_mw": [200.0, 250.0],
            "conventional_mw": [50.0, 60.0],
            "smr_mw": [80.0, 80.0],
        }
    )
    detailed_energy_only, summary_energy_only = calculate_synchronous_support(
        df,
        battery_enabled=True,
        battery_power_mw=100.0,
        battery_inverter_mode="energy_only",
    )
    detailed_grid_forming, summary_grid_forming = calculate_synchronous_support(
        df,
        battery_enabled=True,
        battery_power_mw=100.0,
        battery_inverter_mode="grid_forming",
        grid_forming_support_fraction=0.5,
        black_start_capable=True,
        synthetic_inertia_enabled=True,
    )
    assert detailed_energy_only["bess_synchronous_equivalent_mw"].max() == 0.0
    assert detailed_grid_forming["bess_synchronous_equivalent_mw"].max() == 50.0
    assert summary_grid_forming["grid_forming_support_enabled"] is True
    assert summary_grid_forming["black_start_capable"] is True

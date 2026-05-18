import pandas as pd

from src.ramping_analysis import calculate_evening_ramps, calculate_ramping_kpis, calculate_ramps


def test_ramp_calculation_uses_timestep_difference():
    df = pd.DataFrame({"residual_load_mw": [100.0, 110.0, 90.0]})
    ramps = calculate_ramps(df, "residual_load_mw", dt_hours=1.0)
    assert ramps.tolist() == [0.0, 10.0, -20.0]


def test_evening_ramp_uses_1700_and_2100_points():
    timestamps = pd.date_range("2025-01-01 17:00:00", periods=17, freq="15min")
    df = pd.DataFrame({"timestamp": timestamps, "residual_load_mw": range(len(timestamps))})
    evening = calculate_evening_ramps(df)
    assert len(evening) == 1
    assert evening.loc[0, "evening_ramp_mw"] == 16.0


def test_ramping_kpis_include_evening_and_max_ramps():
    timestamps = pd.date_range("2025-01-01 17:00:00", periods=17, freq="15min")
    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "residual_load_mw": [100, 105, 95, 110, 120, 130, 125, 140, 145, 150, 155, 150, 145, 150, 160, 170, 180],
            "fossil_needed_mw": [20, 25, 15, 30, 35, 40, 38, 45, 50, 55, 60, 58, 55, 57, 62, 65, 70],
            "smr_mw": [50] * 17,
            "smr_ramp_limit_mw": [10] * 17,
        }
    )
    kpis = calculate_ramping_kpis(df, dt_hours=0.25)
    assert kpis["maximum_evening_ramp_mw"] == 80.0
    assert kpis["fossil_ramp_requirement_mw"] >= 0.0

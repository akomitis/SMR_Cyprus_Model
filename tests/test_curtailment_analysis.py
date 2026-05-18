import pandas as pd

from src.curtailment_analysis import calculate_curtailment_summary, combine_production_and_curtailment, monthly_curtailment_summary


def test_weighted_curtailment_rate_is_calculated():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01", "2025-01-02"]),
            "estimated_pv_energy_mwh": [100.0, 200.0],
            "curtailed_pv_energy_mwh": [20.0, 30.0],
            "curtailment_percentage": [20.0, 15.0],
        }
    )
    summary = calculate_curtailment_summary(df)
    assert round(summary["weighted_curtailment_rate_percent"], 6) == round((50 / 300) * 100, 6)


def test_monthly_summary_groups_rows():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-02-01"]),
            "estimated_pv_energy_mwh": [100.0, 200.0, 50.0],
            "curtailed_pv_energy_mwh": [20.0, 30.0, 10.0],
            "curtailment_percentage": [20.0, 15.0, 20.0],
        }
    )
    monthly = monthly_curtailment_summary(df)
    assert len(monthly) == 2
    assert monthly.loc[0, "report_days"] == 2


def test_combination_of_actual_and_curtailed_pv_energy():
    production_df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=4, freq="15min"),
            "pv_mw": [100.0, 100.0, 100.0, 100.0],
        }
    )
    curtailment_df = pd.DataFrame({"curtailed_pv_energy_mwh": [20.0, 30.0]})
    combined_df, summary = combine_production_and_curtailment(production_df, curtailment_df)
    assert combined_df.loc[0, "actual_pv_generation_mwh"] == 100.0
    assert summary["official_curtailed_pv_mwh"] == 50.0
    assert round(summary["annual_official_curtailment_rate_percent"], 6) == round((50 / 150) * 100, 6)

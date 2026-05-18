import pandas as pd

from src.scoring_model import ScoreWeights, calculate_scenario_scores


def test_weights_are_normalised_and_scores_created():
    df = pd.DataFrame(
        {
            "scenario": ["S1", "S4"],
            "total_fossil_mwh": [1000.0, 600.0],
            "total_co2_tonnes": [500.0, 300.0],
            "total_curtailment_mwh": [100.0, 80.0],
            "peak_fossil_needed_mw": [200.0, 150.0],
            "smr_utilisation_percent": [0.0, 80.0],
        }
    )
    result = calculate_scenario_scores(df, ScoreWeights(1, 1, 1, 1, 1))
    assert "weighted_total_score" in result.columns
    assert result.iloc[0]["scenario"] == "S4"


def test_lower_fossil_generation_gives_better_score():
    df = pd.DataFrame(
        {
            "scenario": ["A", "B"],
            "total_fossil_mwh": [900.0, 300.0],
            "total_co2_tonnes": [450.0, 150.0],
            "total_curtailment_mwh": [120.0, 60.0],
            "peak_fossil_needed_mw": [220.0, 110.0],
            "smr_utilisation_percent": [75.0, 75.0],
        }
    )
    result = calculate_scenario_scores(df, ScoreWeights())
    assert result.iloc[0]["scenario"] == "B"

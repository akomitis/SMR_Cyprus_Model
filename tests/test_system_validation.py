import pandas as pd

from src.system_validation import validate_system_balance


def test_balance_difference_columns_are_calculated():
    df = pd.DataFrame(
        {
            "load_mw": [100.0, 100.0],
            "pv_mw": [10.0, 20.0],
            "wind_mw": [5.0, 5.0],
            "conventional_mw": [84.0, 74.0],
        }
    )
    validated, summary = validate_system_balance(df, dt_hours=1.0)
    assert "calculated_residual_mw" in validated.columns
    assert validated.loc[0, "calculated_residual_mw"] == 85.0
    assert validated.loc[0, "conventional_balance_difference_mw"] == -1.0
    assert round(summary["annual_difference_mwh"], 6) == -2.0


def test_validation_status_logic_triggers_review_required():
    df = pd.DataFrame(
        {
            "load_mw": [100.0, 100.0],
            "pv_mw": [0.0, 0.0],
            "wind_mw": [0.0, 0.0],
            "conventional_mw": [120.0, 120.0],
        }
    )
    _, summary = validate_system_balance(df, dt_hours=1.0)
    assert summary["validation_status"] == "Review Required"

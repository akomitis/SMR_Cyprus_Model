import pandas as pd

from src.annual_generation_parser import clean_annual_dataframe


def test_annual_parser_returns_required_columns():
    raw = pd.DataFrame(
        {
            "timestamp": ["2025-01-01 00:15", "2025-01-01 00:00"],
            "timestamp_end": ["2025-01-01 00:30", "2025-01-01 00:15"],
            "load_mw": ["100.5", "99.5"],
            "pv_mw": ["5,0", "4,0"],
            "wind_mw": ["10", "12"],
            "conventional_mw": ["85.5", "83.5"],
        }
    )
    cleaned = clean_annual_dataframe(raw)
    assert list(cleaned.columns) == ["timestamp", "timestamp_end", "load_mw", "pv_mw", "wind_mw", "conventional_mw"]


def test_annual_parser_converts_timestamps_removes_duplicates_and_sorts():
    raw = pd.DataFrame(
        {
            "timestamp": ["2025-01-01 00:15", "2025-01-01 00:00", "2025-01-01 00:15"],
            "timestamp_end": ["2025-01-01 00:30", "2025-01-01 00:15", "2025-01-01 00:30"],
            "load_mw": ["100", "90", "100"],
            "pv_mw": ["5", "4", "5"],
            "wind_mw": ["10", "8", "10"],
            "conventional_mw": ["85", "78", "85"],
        }
    )
    cleaned = clean_annual_dataframe(raw)
    assert pd.api.types.is_datetime64_any_dtype(cleaned["timestamp"])
    assert cleaned["timestamp"].is_monotonic_increasing
    assert cleaned["timestamp"].duplicated().sum() == 0

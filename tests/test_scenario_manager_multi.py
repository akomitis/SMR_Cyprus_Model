from __future__ import annotations

import pandas as pd
import pytest

from src.config import FOSSIL_ASSUMPTIONS_PATH, load_default_assumptions
from src.scenario_manager import run_multiple_scenario_presets


def _sample_dispatch_df() -> pd.DataFrame:
    timestamps = pd.date_range("2025-01-01 00:00:00", periods=6, freq="1h")
    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "timestamp_end": timestamps + pd.Timedelta(hours=1),
            "load_mw": [500, 520, 540, 560, 550, 530],
            "pv_mw": [0, 20, 50, 40, 10, 0],
            "wind_mw": [30, 35, 25, 20, 30, 40],
            "conventional_mw": [470, 465, 465, 500, 510, 490],
        }
    )
    return df.set_index("timestamp", drop=False)


def test_run_multiple_scenario_presets_returns_one_summary_row_per_unique_preset() -> None:
    results, summary_df = run_multiple_scenario_presets(
        _sample_dispatch_df(),
        ["S1_RES_FOSSIL_REFERENCE", "S1_RES_FOSSIL_REFERENCE", "S3_4MODULE_SMR_LOAD_FOLLOWING"],
        global_options={
            "base_assumptions": load_default_assumptions(),
            "tech_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
        },
    )
    assert len(results) == 2
    assert len(summary_df) == 2
    assert set(summary_df["scenario_key"]) == {"S1_RES_FOSSIL_REFERENCE", "S3_4MODULE_SMR_LOAD_FOLLOWING"}


def test_empty_selection_raises_friendly_error() -> None:
    with pytest.raises(ValueError, match="Select at least one scenario preset"):
        run_multiple_scenario_presets(
            _sample_dispatch_df(),
            [],
            global_options={
                "base_assumptions": load_default_assumptions(),
                "tech_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
            },
        )


def test_assumptions_are_included_in_scenario_summary() -> None:
    _, summary_df = run_multiple_scenario_presets(
        _sample_dispatch_df(),
        ["S4_4MODULE_SMR_LOAD_FOLLOWING_BATTERY"],
        global_options={
            "base_assumptions": load_default_assumptions(),
            "tech_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
        },
    )
    row = summary_df.iloc[0]
    assert row["scenario_id"] == "S4"
    assert bool(row["battery_enabled"]) is True
    assert row["smr_modules"] == 4
    assert row["smr_operation_mode"] == "load_following"
    assert "timestamp_run" in summary_df.columns

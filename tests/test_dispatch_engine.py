import pandas as pd

from src.availability_model import AvailabilityConfig
from src.dispatch_engine import run_s1_res_fossil, run_s2_baseload_smr, run_s3_load_following_smr
from src.smr_model import SMRConfig


def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01 00:00:00", periods=3, freq="h"),
            "load_mw": [100, 120, 80],
            "pv_mw": [20, 50, 100],
            "wind_mw": [10, 20, 5],
        }
    )


def test_surplus_creates_curtailment():
    result = run_s1_res_fossil(sample_df())
    assert result.loc[2, "curtailment_mw"] == 25


def test_deficit_creates_fossil_generation():
    result = run_s1_res_fossil(sample_df())
    assert result.loc[0, "fossil_needed_mw"] == 70


def test_baseload_smr_constant():
    result = run_s2_baseload_smr(sample_df(), SMRConfig(module_mw=77, modules=2), AvailabilityConfig(mode="none"))
    assert result["smr_mw"].nunique() == 1
    assert result["smr_mw"].iloc[0] == 154


def test_load_following_respects_min_max():
    config = SMRConfig(module_mw=77, modules=2, min_output_fraction=0.3, ramp_rate_fraction_per_hour=1.0)
    result = run_s3_load_following_smr(sample_df(), config, AvailabilityConfig(mode="none"))
    assert result["smr_mw"].max() <= config.max_capacity_mw() + 1e-9
    assert result["smr_mw"].min() >= 0

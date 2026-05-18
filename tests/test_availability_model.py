import pandas as pd

from src.availability_model import AvailabilityConfig, apply_smr_availability, generate_staggered_outage_schedule
from src.smr_model import SMRConfig


def test_availability_factor_reduces_capacity():
    df = pd.DataFrame({"timestamp": pd.date_range("2025-01-01", periods=4, freq="h")})
    smr = SMRConfig(module_mw=77, modules=4)
    result = apply_smr_availability(df, smr, AvailabilityConfig(mode="factor", availability_factor=0.95))
    assert round(result["available_smr_capacity_mw"].iloc[0], 2) == round(308 * 0.95, 2)


def test_staggered_outage_creates_unavailable_periods():
    index = pd.date_range("2025-01-01", periods=96 * 30, freq="15min")
    schedule = generate_staggered_outage_schedule(index, modules=2, outage_days_per_module=5)
    assert (schedule == 0).any().any()
    assert "module_1_available" in schedule.columns

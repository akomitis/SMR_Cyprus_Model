import pandas as pd

from src.smr_model import SMRConfig


def test_smr_capacity_and_minimum_output():
    config = SMRConfig(module_mw=77, modules=4, min_output_fraction=0.30, ramp_rate_fraction_per_hour=0.20)
    assert config.max_capacity_mw() == 308
    assert round(config.min_output_mw(), 6) == 92.4


def test_smr_ramp_limit_not_exceeded():
    config = SMRConfig(module_mw=77, modules=2, min_output_fraction=0.3, ramp_rate_fraction_per_hour=0.2)
    net_load = pd.Series([50, 200, 154, 0, 120])
    dispatch = config.dispatch_load_following(net_load, dt_hours=1.0)
    deltas = dispatch.diff().abs().fillna(0)
    assert (deltas <= config.ramp_limit_mw(1.0) + 1e-9).all()


def test_smr_ramp_limit_calculation():
    config = SMRConfig(module_mw=77, modules=4, min_output_fraction=0.3, ramp_rate_fraction_per_hour=0.2)
    assert config.ramp_limit_mw(0.25) == 15.4

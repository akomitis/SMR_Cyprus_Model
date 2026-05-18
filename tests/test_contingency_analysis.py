import pandas as pd

from src.contingency_analysis import calculate_contingency_kpis
from src.smr_model import SMRConfig


def test_contingency_calculation_works():
    df = pd.DataFrame({"load_mw": [200.0, 300.0, 250.0]})
    tech_table = pd.DataFrame({"available_capacity_mw": [440.0, 307.0]})
    summary = calculate_contingency_kpis(df, SMRConfig(module_mw=77, modules=4), tech_table)
    assert summary["largest_smr_contingency_mw"] == 77
    assert summary["largest_total_contingency_mw"] == 440.0

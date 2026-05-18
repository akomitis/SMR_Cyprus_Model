import io

import pandas as pd

from src.curtailment_parser import parse_curtailment_file


def test_parse_curtailment_csv_with_expected_columns():
    content = """Date of Curtailment,Total Estimated Energy of the day,Total Estimated Curtailed Energy,Percentage of Curtailed Energy
01/01/2025,100,20,20
02/01/2025,200,30,15
"""
    df = parse_curtailment_file(io.BytesIO(content.encode("utf-8")), filename="curtailments_2025_extracted_summary.csv")
    assert list(df.columns[:4]) == ["date", "start_time", "end_time", "instruction_from_tsoc"]
    assert float(df.loc[0, "curtailed_pv_energy_mwh"]) == 20.0


def test_column_normalisation_and_numeric_conversion():
    content = """date,estimated_pv_energy_mwh,curtailed_pv_energy_mwh,curtailment_percentage
03/01/2025,"966.3","21","64.6"
"""
    df = parse_curtailment_file(io.BytesIO(content.encode("utf-8")), filename="curtailments.csv")
    assert pd.notna(df.loc[0, "date"])
    assert df.loc[0, "estimated_pv_energy_mwh"] == 966.3
    assert df.loc[0, "curtailment_percentage"] == 64.6


def test_missing_optional_columns_are_preserved_as_nan():
    content = """Date,Total Estimated Curtailed Energy
04/01/2025,10
"""
    df = parse_curtailment_file(io.BytesIO(content.encode("utf-8")), filename="curtailments.csv")
    assert "ripple_cutoff_energy_mwh" in df.columns
    assert pd.isna(df.loc[0, "ripple_cutoff_energy_mwh"])

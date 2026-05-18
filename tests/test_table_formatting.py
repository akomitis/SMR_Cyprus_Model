import pandas as pd

from src.table_formatting import format_dataframe_for_display, format_number, humanize_column_name


def test_friendly_column_names_are_used():
    assert humanize_column_name("load_mw") == "Electricity Demand (MW)"
    assert humanize_column_name("curtailed_pv_energy_mwh") == "Official Curtailed RES/PV Energy (MWh)"


def test_percentage_and_mwh_formatting():
    assert format_number(42.56, "percent") == "42.6 %"
    assert format_number(1234.0, "mwh") == "1,234"


def test_missing_values_are_rendered_cleanly():
    df = pd.DataFrame({"curtailment_percentage": [None], "estimated_pv_energy_mwh": [1234.0]})
    formatted = format_dataframe_for_display(df)
    assert formatted.iloc[0, 0] == "—"
    assert formatted.iloc[0, 1] == "1,234"

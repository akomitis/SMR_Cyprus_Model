"""Human-readable labels, glossary text, and display formatting helpers."""

from __future__ import annotations

import math

import pandas as pd

COLUMN_LABELS = {
    "timestamp": "Timestamp",
    "timestamp_end": "Interval End Timestamp",
    "load_mw": "Electricity Demand (MW)",
    "pv_mw": "PV Generation (MW)",
    "wind_mw": "Wind Generation (MW)",
    "conventional_mw": "Measured Conventional Generation (MW)",
    "residual_load_mw": "Residual Demand after PV and Wind (MW)",
    "smr_mw": "SMR Generation (MW)",
    "fossil_needed_mw": "Fossil Generation Required (MW)",
    "curtailment_mw": "Renewable Curtailment (MW)",
    "battery_charge_mw": "Battery Charging (MW)",
    "battery_discharge_mw": "Battery Discharging (MW)",
    "battery_soc_mwh": "Battery State of Charge (MWh)",
    "load_mwh": "Total Electricity Demand (MWh)",
    "pv_mwh": "Total PV Generation (MWh)",
    "wind_mwh": "Total Wind Generation (MWh)",
    "conventional_mwh": "Total Conventional Generation (MWh)",
}

KPI_LABELS = {
    "total_load_mwh": "Total Electricity Demand",
    "total_pv_mwh": "Total PV Generation",
    "total_wind_mwh": "Total Wind Generation",
    "total_res_mwh": "Total Renewable Generation",
    "total_smr_mwh": "Total SMR Generation",
    "total_fossil_mwh": "Fossil Generation Required",
    "total_curtailment_mwh": "Renewable Curtailment",
    "total_co2_tonnes": "Estimated CO2 Emissions",
    "fossil_reduction_vs_S1_mwh": "Fossil Generation Reduction vs Reference",
    "co2_reduction_vs_S1_tonnes": "CO2 Reduction vs Reference",
    "res_utilisation_percent": "Renewable Utilisation Rate",
    "fuel_reduction_vs_S1_tonnes": "Fuel Reduction vs Reference",
    "total_fuel_mass_tonnes": "Estimated Fuel Use",
    "peak_fossil_needed_mw": "Peak Fossil Generation Required",
    "peak_residual_load_mw": "Peak Residual Demand",
    "minimum_residual_load_mw": "Minimum Residual Demand",
    "maximum_curtailment_mw": "Maximum Renewable Curtailment",
    "total_fuel_energy_mwh": "Fuel Energy Input",
    "smr_share_percent": "SMR Share of Electricity Demand",
    "fossil_share_percent": "Fossil Share of Electricity Demand",
    "curtailment_percent_of_available_res": "Curtailment Rate of Available Renewable Generation",
    "equivalent_battery_cycles": "Equivalent Battery Cycles",
}

SCENARIO_LABELS = {
    "S0": "S0 Real Baseline",
    "S1": "S1 RES + Fossil Reference",
    "S2": "S2 Baseload SMR",
    "S3": "S3 Load-Following SMR",
    "S4": "S4 Load-Following SMR + Battery",
    "S5": "S5 Sensitivity Analysis",
}

SCENARIO_EXPLANATIONS = {
    "S0": "Shows the actual measured 2025 Cyprus system operation.",
    "S1": "PV and wind are used first. Fossil generation covers what remains.",
    "S2": "The SMR runs at constant output all the time.",
    "S3": "The SMR changes output to follow residual demand after PV and wind.",
    "S4": "The SMR operates flexibly and the battery stores surplus electricity.",
    "S5": "This tests whether conclusions change when assumptions are varied.",
}

TERM_HELP = {
    "SMR": "A Small Modular Reactor is a smaller nuclear reactor designed to be built in modules rather than as one very large plant.",
    "PV": "PV stands for photovoltaic solar generation.",
    "RES": "RES means renewable energy sources, here mainly PV and wind generation.",
    "Load-following": "Load-following means changing plant output over time to match changing electricity demand after renewables.",
    "Baseload": "Baseload means operating at a near-constant output level for most or all of the time.",
    "Curtailment": "Curtailment means electricity that could have been generated or used but is not accepted by the system because supply exceeds demand or system limits.",
    "Residual demand": "Residual demand is the electricity demand remaining after PV and wind generation have been subtracted.",
    "Fossil generation required": "This is the electricity still supplied by fossil units after PV, wind, SMR, and battery actions are taken into account.",
    "Ramp rate": "Ramp rate is how quickly the SMR can increase or decrease output.",
    "Minimum stable output": "This is the lowest power level at which the SMR is assumed to be able to operate steadily.",
    "Battery state of charge": "State of charge is the amount of energy stored in the battery at a given time.",
    "CO2 emissions estimate": "This is an indicative estimate of carbon dioxide emissions from remaining fossil generation based on fuel and efficiency assumptions.",
    "Sensitivity analysis": "Sensitivity analysis checks whether the conclusions change when key assumptions are varied.",
}


def prettify_label(name: str) -> str:
    """Return a user-facing label for a technical column or KPI name."""
    if name in COLUMN_LABELS:
        return COLUMN_LABELS[name]
    if name in KPI_LABELS:
        return KPI_LABELS[name]
    return name.replace("_", " ").title()


def rename_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns using friendly labels."""
    return df.rename(columns={col: prettify_label(col) for col in df.columns})


def _format_numeric_value(column: str, value: object) -> object:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    if not isinstance(value, (int, float)):
        return value
    lowered = column.lower()
    if "percent" in lowered or lowered.endswith("%"):
        return f"{value:,.1f} %"
    if "mw" in lowered and "mwh" not in lowered:
        return f"{value:,.1f}"
    if "mwh" in lowered:
        return f"{value:,.0f}"
    if "tonnes" in lowered or "co2" in lowered:
        return f"{value:,.0f}"
    return f"{value:,.2f}"


def format_table_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns and format numeric content for the Streamlit UI."""
    formatted = rename_for_display(df.copy())
    for column in formatted.columns:
        if pd.api.types.is_numeric_dtype(formatted[column]):
            formatted[column] = formatted[column].apply(lambda value: _format_numeric_value(column, value))
    return formatted

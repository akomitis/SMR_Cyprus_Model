"""CySMR-Flex Streamlit application."""

from __future__ import annotations

import io
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from src.annual_generation_parser import list_annual_candidates, parse_annual_generation_file, parse_primary_annual_file_from_raw, save_clean_annual_dataset
from src.availability_model import AvailabilityConfig
from src.baseline_analysis import add_residual_load, baseline_capacity_factor_summary, baseline_comparison, calculate_baseline_kpis, daily_statistics, evening_ramp_series, monthly_summary
from src.battery_model import BatteryConfig
from src.config import DEFAULT_ASSUMPTIONS_PATH, DEFAULT_REPORT_PATH, FOSSIL_ASSUMPTIONS_PATH, FIGURES_DIR, PRIMARY_CLEAN_DATASET_PATH, detect_primary_annual_file, ensure_project_directories, load_default_assumptions
from src.contingency_analysis import calculate_contingency_kpis
from src.curtailment_analysis import calculate_curtailment_summary, calculate_official_res_pv_curtailment_from_generation, combine_production_and_curtailment, compare_simulated_vs_official_curtailment, monthly_curtailment_summary
from src.curtailment_parser import parse_curtailment_file
from src.cost_model import CostConfig
from src.data_validation import detect_time_resolution, validation_summary
from src.dispatch_engine import run_all_scenarios
from src.export_utils import create_timestamped_output_folder, export_all_figures, export_human_readable_workbook, export_scenario_results, save_dataframe_csv, save_excel_workbook, save_json
from src.flexible_demand import FlexibleDemandConfig
from src.logging_utils import setup_logger
from src.plotting import (
    plot_average_daily_profile,
    plot_battery_soc,
    plot_capacity_factor_comparison,
    plot_co2_comparison,
    plot_contingency_comparison,
    plot_curtailment_daily_series,
    plot_curtailment_comparison,
    plot_dispatch_period,
    plot_duration_curve,
    plot_evening_ramp_distribution,
    plot_flexible_demand_utilisation,
    plot_fossil_generation_comparison,
    plot_fossil_by_technology,
    plot_fossil_reduction_vs_curtailment_scatter,
    plot_generation_mix_stacked,
    plot_kpi_bar,
    plot_monthly_curtailment,
    plot_monthly_energy,
    plot_official_vs_simulated_curtailment,
    plot_ramp_duration_curve,
    plot_res_capacity_breakdown,
    plot_res_utilisation_comparison,
    plot_reserve_margin,
    plot_scenario_scores,
    plot_sensitivity_scatter_or_heatmap,
    plot_smr_availability,
    plot_smr_output_duration_curve,
    plot_smr_utilisation_comparison,
    plot_synchronous_support,
    plot_system_balance_validation,
    plot_time_series,
)
from src.res_capacity import RESCapacityAssumptions, calculate_capacity_factors, capacity_assumptions_to_dataframe, load_res_capacity_assumptions, save_res_capacity_assumptions
from src.ramping_analysis import calculate_evening_ramps, calculate_ramps
from src.report_generator import generate_markdown_report
from src.result_interpreter import check_result_consistency, generate_cautions, generate_dashboard_findings, generate_plain_language_findings, identify_best_scenarios, interpret_curtailment_vs_scenarios, interpret_official_curtailment, interpret_scenario_summary
from src.scenario_manager import apply_multipliers, run_multiple_scenario_presets, run_scenario_preset, run_sensitivity_grid
from src.scenario_presets import CORE_THESIS_SCENARIOS, SCENARIO_CATEGORIES, apply_preset_to_config, copy_preset_to_custom, get_all_preset_options, get_preset, get_presets_by_keys, get_scenarios_for_category, preset_to_assumption_summary
from src.scoring_model import ScoreWeights
from src.smr_model import SMRConfig
from src.system_validation import validate_system_balance
from src.table_formatting import format_dataframe_for_display
from src.tsoc_export_parser import merge_secondary_exports, parse_secondary_export_file, save_secondary_export_dataset
from src.ui_components import render_explanation_panel, render_info_box, render_kpi_card, render_metric_row, render_page_title, render_section_header, render_success_box, render_warning_box
from src.ui_labels import TERM_HELP
from src.ui_style import inject_global_styles
from src.ui_text import CURTAILMENT_METHOD_NOTE, CURTAILMENT_SCALE_NOTE, IMPORTANT_WARNINGS, OFFICIAL_CURTAILMENT_SUMMARY_NOTE

st.set_page_config(page_title="CySMR-Flex", layout="wide")
logger = setup_logger("cysmr_flex_app")
SOURCE_CAPTION = "Source: Model output based on Cyprus electricity system data and selected scenario assumptions."
PV_CASES = {
    "2025 Measured PV": 1.00,
    "Moderate PV Growth": 1.25,
    "High PV Growth": 1.50,
    "Extreme PV Stress Test": 2.00,
    "Custom PV Multiplier": None,
}


def startup_checks() -> None:
    ensure_project_directories()


def initialise_state() -> None:
    defaults = {
        "cleaned_df": None,
        "validation": None,
        "validation_df": None,
        "annual_metadata": None,
        "secondary_exports": None,
        "curtailment_df": None,
        "curtailment_meta": None,
        "curtailment_summary": None,
        "curtailment_monthly_df": None,
        "official_pv_validation_df": None,
        "official_pv_validation_summary": None,
        "capacity_factor_df": None,
        "capacity_factor_summary": None,
        "official_vs_simulated_curtailment_df": None,
        "balance_validation_df": None,
        "balance_validation_summary": None,
        "scenario_results": {},
        "summary_df": None,
        "scenario_summary": None,
        "score_df": None,
        "sensitivity_df": None,
        "fossil_by_technology": {},
        "fossil_by_station": {},
        "reserve_results": {},
        "ramping_results": {},
        "grid_support_results": {},
        "assumptions": load_default_assumptions(),
        "custom_assumptions": load_default_assumptions(),
        "selected_preset_key": CORE_THESIS_SCENARIOS[0],
        "copied_custom_preset": None,
        "fossil_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
        "res_capacity_assumptions": load_res_capacity_assumptions(),
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def maybe_load_existing_dataset() -> None:
    if st.session_state["cleaned_df"] is None and PRIMARY_CLEAN_DATASET_PATH.exists():
        df = pd.read_csv(PRIMARY_CLEAN_DATASET_PATH, parse_dates=["timestamp", "timestamp_end"])
        st.session_state["cleaned_df"] = df
        summary = validation_summary(df, file_type="annual_generation_2025", sheet_name="unknown", source_file=PRIMARY_CLEAN_DATASET_PATH.name)
        st.session_state["validation"] = summary
        st.session_state["validation_df"] = pd.DataFrame(list(summary.items()), columns=["Metric", "Value"])
        _update_balance_validation(df)
        _update_official_curtailment_context()


def _update_balance_validation(df: pd.DataFrame) -> None:
    dt_hours = detect_time_resolution(df).dt_hours
    balance_df, balance_summary = validate_system_balance(add_residual_load(df), dt_hours)
    st.session_state["balance_validation_df"] = balance_df
    st.session_state["balance_validation_summary"] = balance_summary


def _update_official_curtailment_context() -> None:
    curtailment_df = st.session_state.get("curtailment_df")
    cleaned_df = st.session_state.get("cleaned_df")
    res_capacity = st.session_state.get("res_capacity_assumptions")
    if curtailment_df is not None and not curtailment_df.empty:
        st.session_state["curtailment_summary"] = calculate_curtailment_summary(curtailment_df)
        st.session_state["curtailment_monthly_df"] = monthly_curtailment_summary(curtailment_df)
    else:
        st.session_state["curtailment_summary"] = None
        st.session_state["curtailment_monthly_df"] = None
    if cleaned_df is not None and curtailment_df is not None and not curtailment_df.empty:
        official_df, official_summary = combine_production_and_curtailment(cleaned_df, curtailment_df)
        st.session_state["official_pv_validation_df"] = official_df
        st.session_state["official_pv_validation_summary"] = official_summary
    else:
        st.session_state["official_pv_validation_df"] = None
        st.session_state["official_pv_validation_summary"] = None
    if cleaned_df is not None and res_capacity is not None:
        capacity_summary = calculate_capacity_factors(cleaned_df, res_capacity, st.session_state.get("curtailment_summary"))
        st.session_state["capacity_factor_summary"] = capacity_summary
        st.session_state["capacity_factor_df"] = pd.DataFrame([capacity_summary])
    else:
        st.session_state["capacity_factor_summary"] = None
        st.session_state["capacity_factor_df"] = None
    _update_official_vs_simulated()


def _update_official_vs_simulated() -> None:
    summary_df = st.session_state.get("summary_df")
    official_summary = st.session_state.get("official_pv_validation_summary") or st.session_state.get("curtailment_summary")
    if summary_df is not None and official_summary:
        st.session_state["official_vs_simulated_curtailment_df"] = compare_simulated_vs_official_curtailment(summary_df, official_summary)
    else:
        st.session_state["official_vs_simulated_curtailment_df"] = None


def display_dataframe(df: pd.DataFrame, table_type: str | None = None) -> None:
    st.dataframe(format_dataframe_for_display(df, table_type=table_type), use_container_width=True, hide_index=True)


def annual_unit_settings(summary_df: pd.DataFrame, preferred_unit: str) -> tuple[float, str]:
    if preferred_unit == "GWh":
        return 1000.0, "GWh"
    numeric_cols = [col for col in ["total_fossil_mwh", "total_curtailment_mwh", "total_load_mwh"] if col in summary_df.columns]
    if numeric_cols and float(summary_df[numeric_cols].max().max()) > 10000:
        return 1000.0, "GWh"
    return 1.0, "MWh"


def build_configs() -> tuple[SMRConfig, BatteryConfig, dict, pd.DataFrame, AvailabilityConfig, FlexibleDemandConfig, dict, CostConfig, ScoreWeights]:
    a = st.session_state["assumptions"]
    smr = SMRConfig(
        module_mw=float(a["smr"]["module_mw"]),
        modules=int(a["smr"]["default_modules"]),
        min_output_fraction=float(a["smr"]["min_output_fraction"]),
        ramp_rate_fraction_per_hour=float(a["smr"]["ramp_rate_fraction_per_hour"]),
        allow_module_shutdown=bool(a["smr"]["allow_module_shutdown"]),
    )
    battery = BatteryConfig(
        power_mw=float(a["battery"]["power_mw"]),
        energy_mwh=float(a["battery"]["energy_mwh"]),
        round_trip_efficiency=float(a["battery"]["round_trip_efficiency"]),
        initial_soc_fraction=float(a["battery"]["initial_soc_fraction"]),
        min_soc_fraction=float(a["battery"]["min_soc_fraction"]),
        max_soc_fraction=float(a["battery"]["max_soc_fraction"]),
    )
    availability = AvailabilityConfig(
        mode=str(a["smr"].get("availability_mode", "none")),
        availability_factor=float(a["smr"].get("availability_factor", 0.95)),
        outage_days_per_module=int(a["smr"].get("outage_days_per_module", 18)),
        stagger_outages=bool(a["smr"].get("stagger_outages", True)),
    )
    flexible = FlexibleDemandConfig(
        enabled=bool(a["flexible_demand"]["enabled"]),
        demand_type=str(a["flexible_demand"]["demand_type"]),
        capacity_mw=float(a["flexible_demand"]["capacity_mw"]),
        minimum_operating_power_mw=float(a["flexible_demand"]["minimum_operating_power_mw"]),
        priority=str(a["flexible_demand"]["priority"]),
        desalination_kwh_per_m3=float(a["flexible_demand"]["desalination_kwh_per_m3"]),
        electrolysis_kwh_per_kg_h2=float(a["flexible_demand"]["electrolysis_kwh_per_kg_h2"]),
    )
    reserve = a["reserve"]
    cost = CostConfig(**a["cost"])
    scoring = ScoreWeights(**a["scoring"])
    return smr, battery, a["fossil"], st.session_state["fossil_table"], availability, flexible, reserve, cost, scoring


def build_configs_from_assumptions(
    assumptions: dict,
) -> tuple[SMRConfig, BatteryConfig, dict, AvailabilityConfig, FlexibleDemandConfig, dict, CostConfig, ScoreWeights]:
    smr = SMRConfig(
        module_mw=float(assumptions["smr"]["module_mw"]),
        modules=int(assumptions["smr"]["default_modules"]),
        min_output_fraction=float(assumptions["smr"]["min_output_fraction"]),
        ramp_rate_fraction_per_hour=float(assumptions["smr"]["ramp_rate_fraction_per_hour"]),
        allow_module_shutdown=bool(assumptions["smr"]["allow_module_shutdown"]),
    )
    battery = BatteryConfig(
        power_mw=float(assumptions["battery"]["power_mw"]),
        energy_mwh=float(assumptions["battery"]["energy_mwh"]),
        round_trip_efficiency=float(assumptions["battery"]["round_trip_efficiency"]),
        initial_soc_fraction=float(assumptions["battery"]["initial_soc_fraction"]),
        min_soc_fraction=float(assumptions["battery"]["min_soc_fraction"]),
        max_soc_fraction=float(assumptions["battery"]["max_soc_fraction"]),
    )
    availability = AvailabilityConfig(
        mode=str(assumptions["smr"].get("availability_mode", "none")),
        availability_factor=float(assumptions["smr"].get("availability_factor", 0.95)),
        outage_days_per_module=int(assumptions["smr"].get("outage_days_per_module", 18)),
        stagger_outages=bool(assumptions["smr"].get("stagger_outages", True)),
    )
    flexible = FlexibleDemandConfig(
        enabled=bool(assumptions["flexible_demand"]["enabled"]),
        demand_type=str(assumptions["flexible_demand"]["demand_type"]),
        capacity_mw=float(assumptions["flexible_demand"]["capacity_mw"]),
        minimum_operating_power_mw=float(assumptions["flexible_demand"]["minimum_operating_power_mw"]),
        priority=str(assumptions["flexible_demand"]["priority"]),
        desalination_kwh_per_m3=float(assumptions["flexible_demand"]["desalination_kwh_per_m3"]),
        electrolysis_kwh_per_kg_h2=float(assumptions["flexible_demand"]["electrolysis_kwh_per_kg_h2"]),
    )
    reserve = assumptions["reserve"]
    cost = CostConfig(**assumptions["cost"])
    scoring = ScoreWeights(**assumptions["scoring"])
    return smr, battery, assumptions["fossil"], availability, flexible, reserve, cost, scoring


def get_selected_preset() -> dict:
    return get_preset(st.session_state["selected_preset_key"])


def render_preset_information_card(preset: dict) -> None:
    render_info_box(
        f"{preset['id']} - {preset['short_name']}",
        (
            f"Category: {preset['category_display_name']}  \n"
            f"Measured or simulated: {preset['measured_or_simulated']}  \n"
            f"Confidence level: {preset['confidence_level']}  \n"
            f"Purpose: {preset['purpose']}"
        ),
    )
    render_metric_row(
        [
            {"label": "PV case", "value": preset["pv_case_label"]},
            {"label": "RES input basis", "value": "Accepted RES after curtailment" if preset.get("res_input_basis", "accepted") == "accepted" else "Estimated available RES before curtailment"},
            {"label": "SMR capacity", "value": f"{preset['smr_capacity_mw']:,.0f}" if preset["smr_enabled"] else "Disabled", "unit": "MW" if preset["smr_enabled"] else None, "color": "purple"},
            {"label": "Battery", "value": f"{preset['battery_inverter_mode']} | {preset['battery_power_mw']:,.0f} / {preset['battery_energy_mwh']:,.0f}" if preset["battery_enabled"] else "Disabled", "unit": "MW/MWh" if preset["battery_enabled"] else None, "color": "blue"},
            {"label": "Flexible demand", "value": f"{preset['flexible_demand_type']} ({preset['flexible_demand_capacity_mw']:,.0f} MW)" if preset["flexible_demand_enabled"] else "Disabled", "color": "green"},
        ]
    )


def render_preset_assumption_summary(preset: dict) -> None:
    display_dataframe(pd.DataFrame([preset_to_assumption_summary(preset)]), table_type="scenario_assumptions")


def render_custom_assumption_editor(assumptions: dict, prefix: str = "custom") -> dict:
    updated = assumptions
    render_section_header("Stress-Test Multipliers", "These controls scale the measured 2025 profiles for exploratory scenario analysis.")
    multiplier_cols = st.columns(3)
    with multiplier_cols[0]:
        updated["simulation"]["pv_multiplier"] = st.number_input("PV multiplier", key=f"{prefix}_pv_multiplier", value=float(updated["simulation"].get("pv_multiplier", 1.0)), min_value=0.0, step=0.05)
    with multiplier_cols[1]:
        updated["simulation"]["wind_multiplier"] = st.number_input("Wind multiplier", key=f"{prefix}_wind_multiplier", value=float(updated["simulation"].get("wind_multiplier", 1.0)), min_value=0.0, step=0.05)
    with multiplier_cols[2]:
        updated["simulation"]["load_multiplier"] = st.number_input("Electricity demand multiplier", key=f"{prefix}_load_multiplier", value=float(updated["simulation"].get("load_multiplier", 1.0)), min_value=0.0, step=0.05)
    updated["simulation"]["res_input_basis"] = st.selectbox(
        "RES input basis",
        ["accepted", "estimated_available"],
        index=["accepted", "estimated_available"].index(str(updated["simulation"].get("res_input_basis", "accepted"))),
        key=f"{prefix}_res_input_basis",
        format_func=lambda value: "Accepted RES after curtailment" if value == "accepted" else "Estimated available RES before curtailment",
    )
    tabs = st.tabs(["SMR", "Battery", "Fossil Fleet", "Installed RES Capacity", "Curtailment / RES Input Basis", "Grid Operation Indicators", "Flexible Demand", "Cost Context", "Scoring Weights"])
    with tabs[0]:
        updated["smr"]["module_mw"] = st.number_input("Module capacity (MWe)", key=f"{prefix}_module_mw", value=float(updated["smr"]["module_mw"]), min_value=1.0, help=TERM_HELP["SMR"])
        updated["smr"]["default_modules"] = st.number_input("Number of modules", key=f"{prefix}_modules", value=int(updated["smr"]["default_modules"]), min_value=0, max_value=6)
        updated["smr"]["min_output_fraction"] = st.slider("Minimum stable output", 0.0, 1.0, float(updated["smr"]["min_output_fraction"]), 0.05, key=f"{prefix}_min_output", help=TERM_HELP["Minimum stable output"])
        updated["smr"]["ramp_rate_fraction_per_hour"] = st.slider("Ramp rate fraction per hour", 0.0, 1.0, float(updated["smr"]["ramp_rate_fraction_per_hour"]), 0.01, key=f"{prefix}_ramp_rate", help=TERM_HELP["Ramp rate"])
        updated["smr"]["allow_module_shutdown"] = st.checkbox("Allow module shutdown", key=f"{prefix}_shutdown", value=bool(updated["smr"].get("allow_module_shutdown", False)))
        updated["smr"]["availability_mode"] = st.selectbox("SMR availability mode", ["none", "factor", "staggered"], index=["none", "factor", "staggered"].index(str(updated["smr"].get("availability_mode", "none"))), key=f"{prefix}_availability_mode")
        updated["smr"]["availability_factor"] = st.number_input("Annual availability factor", key=f"{prefix}_availability_factor", value=float(updated["smr"].get("availability_factor", 0.95)), min_value=0.0, max_value=1.0)
        updated["smr"]["outage_days_per_module"] = st.number_input("Outage days per module", key=f"{prefix}_outage_days", value=int(updated["smr"].get("outage_days_per_module", 18)), min_value=0, max_value=365)
        updated["smr"]["stagger_outages"] = st.checkbox("Stagger outages", key=f"{prefix}_stagger", value=bool(updated["smr"].get("stagger_outages", True)))
    with tabs[1]:
        updated["battery"]["power_mw"] = st.number_input("Battery power (MW)", key=f"{prefix}_battery_power", value=float(updated["battery"]["power_mw"]), min_value=0.0)
        updated["battery"]["energy_mwh"] = st.number_input("Battery energy (MWh)", key=f"{prefix}_battery_energy", value=float(updated["battery"]["energy_mwh"]), min_value=0.0)
        updated["battery"]["round_trip_efficiency"] = st.number_input("Battery round-trip efficiency", key=f"{prefix}_battery_rte", value=float(updated["battery"]["round_trip_efficiency"]), min_value=0.01, max_value=1.0)
        updated["battery"]["initial_soc_fraction"] = st.number_input("Initial state of charge", key=f"{prefix}_battery_soc_initial", value=float(updated["battery"]["initial_soc_fraction"]), min_value=0.0, max_value=1.0)
        updated["battery"]["min_soc_fraction"] = st.number_input("Minimum state of charge", key=f"{prefix}_battery_soc_min", value=float(updated["battery"]["min_soc_fraction"]), min_value=0.0, max_value=1.0)
        updated["battery"]["max_soc_fraction"] = st.number_input("Maximum state of charge", key=f"{prefix}_battery_soc_max", value=float(updated["battery"]["max_soc_fraction"]), min_value=0.0, max_value=1.0)
        updated["battery"]["battery_inverter_mode"] = st.selectbox(
            "Battery inverter mode",
            ["energy_only", "grid_support", "grid_forming"],
            index=["energy_only", "grid_support", "grid_forming"].index(str(updated["battery"].get("battery_inverter_mode", "energy_only"))),
            key=f"{prefix}_battery_inverter_mode",
            format_func=lambda value: {
                "energy_only": "Energy-only battery",
                "grid_support": "Grid-support battery",
                "grid_forming": "Grid-forming battery",
            }[value],
        )
        updated["battery"]["grid_support_reserve_fraction"] = st.number_input("Grid-support reserve fraction", key=f"{prefix}_battery_grid_support_fraction", value=float(updated["battery"].get("grid_support_reserve_fraction", 0.20)), min_value=0.0, max_value=1.0)
        updated["battery"]["grid_forming_support_fraction"] = st.number_input("Grid-forming support fraction", key=f"{prefix}_battery_grid_forming_fraction", value=float(updated["battery"].get("grid_forming_support_fraction", 0.50)), min_value=0.0, max_value=1.0)
        updated["battery"]["black_start_capable"] = st.checkbox("Black-start capable", key=f"{prefix}_battery_black_start", value=bool(updated["battery"].get("black_start_capable", True)))
        updated["battery"]["synthetic_inertia_enabled"] = st.checkbox("Synthetic inertia enabled", key=f"{prefix}_battery_synthetic_inertia", value=bool(updated["battery"].get("synthetic_inertia_enabled", True)))
    with tabs[2]:
        updated["fossil"]["mode"] = st.selectbox("Fossil modelling mode", ["average", "technology-specific", "cyprus-fleet"], index=["average", "technology-specific", "cyprus-fleet"].index(updated["fossil"].get("mode", "average")), key=f"{prefix}_fossil_mode")
        updated["fossil"]["average_efficiency"] = st.number_input("Average fossil efficiency", key=f"{prefix}_fossil_eff", value=float(updated["fossil"]["average_efficiency"]), min_value=0.05, max_value=1.0)
        updated["fossil"]["emission_factor_kgco2_per_mwh_fuel"] = st.number_input("Average emission factor (kgCO2/MWh fuel)", key=f"{prefix}_fossil_ef", value=float(updated["fossil"]["emission_factor_kgco2_per_mwh_fuel"]), min_value=0.0)
    with tabs[3]:
        res_assumptions = st.session_state.get("res_capacity_assumptions")
        if res_assumptions is not None:
            display_dataframe(capacity_assumptions_to_dataframe(res_assumptions), table_type="res_capacity")
            st.caption("Installed capacity is used for capacity-factor and plausibility checks, not direct curtailment calculation.")
    with tabs[4]:
        render_warning_box("RES basis note", "Estimated available RES before curtailment is reconstructed from accepted generation and official curtailment data. It is an estimate, not a directly measured 15-minute dataset.")
        st.write("Accepted RES after curtailment uses the annual production file directly. Estimated available RES before curtailment is used for scenario stress-testing when official curtailment data are available.")
    with tabs[5]:
        updated["reserve"]["include_battery"] = st.checkbox("Include battery in reserve margin", key=f"{prefix}_reserve_battery", value=bool(updated["reserve"]["include_battery"]))
        updated["reserve"]["include_res"] = st.checkbox("Include PV and wind in reserve margin", key=f"{prefix}_reserve_res", value=bool(updated["reserve"]["include_res"]))
        updated["reserve"]["include_smr"] = st.checkbox("Include SMR in reserve margin", key=f"{prefix}_reserve_smr", value=bool(updated["reserve"]["include_smr"]))
        updated["reserve"]["conventional_available_mw"] = st.number_input("Conventional available capacity override (MW, optional)", key=f"{prefix}_reserve_conventional", value=float(updated["reserve"].get("conventional_available_mw", 0)), min_value=0.0)
        updated["reserve"]["synchronous_support_threshold_percent"] = st.number_input("Minimum synchronous support screening threshold (%)", key=f"{prefix}_synchronous_support_threshold", value=float(updated["reserve"].get("synchronous_support_threshold_percent", 25.0)), min_value=0.0, max_value=100.0)
        render_warning_box("Grid-forming BESS caution", "Grid-forming BESS is represented as a screening-level system-support assumption. Detailed frequency/transient stability would require DIgSILENT PowerFactory, PSS/E, PSCAD, MATLAB/Simulink, ETAP or similar tools.")
    with tabs[6]:
        updated["flexible_demand"]["enabled"] = st.checkbox("Enable flexible demand", key=f"{prefix}_flex_enabled", value=bool(updated["flexible_demand"]["enabled"]))
        updated["flexible_demand"]["demand_type"] = st.selectbox("Flexible demand type", ["generic", "desalination", "hydrogen"], index=["generic", "desalination", "hydrogen"].index(updated["flexible_demand"]["demand_type"]), key=f"{prefix}_flex_type")
        updated["flexible_demand"]["capacity_mw"] = st.number_input("Flexible demand capacity (MW)", key=f"{prefix}_flex_capacity", value=float(updated["flexible_demand"]["capacity_mw"]), min_value=0.0)
        updated["flexible_demand"]["minimum_operating_power_mw"] = st.number_input("Minimum operating power (MW)", key=f"{prefix}_flex_min_power", value=float(updated["flexible_demand"]["minimum_operating_power_mw"]), min_value=0.0)
        updated["flexible_demand"]["priority"] = st.selectbox("Flexible demand priority", ["before_battery", "after_battery"], index=["before_battery", "after_battery"].index(updated["flexible_demand"]["priority"]), key=f"{prefix}_flex_priority")
        updated["flexible_demand"]["desalination_kwh_per_m3"] = st.number_input("Desalination kWh per m3", key=f"{prefix}_desalination", value=float(updated["flexible_demand"]["desalination_kwh_per_m3"]), min_value=0.1)
        updated["flexible_demand"]["electrolysis_kwh_per_kg_h2"] = st.number_input("Electrolysis kWh per kg H2", key=f"{prefix}_hydrogen", value=float(updated["flexible_demand"]["electrolysis_kwh_per_kg_h2"]), min_value=0.1)
    with tabs[7]:
        updated["cost"]["enabled"] = st.checkbox("Enable cost context", key=f"{prefix}_cost_enabled", value=bool(updated["cost"]["enabled"]))
        updated["cost"]["fuel_cost_eur_per_tonne_hfo"] = st.number_input("Fuel cost EUR per tonne HFO", key=f"{prefix}_cost_hfo", value=float(updated["cost"]["fuel_cost_eur_per_tonne_hfo"]), min_value=0.0)
        updated["cost"]["fuel_cost_eur_per_tonne_diesel"] = st.number_input("Fuel cost EUR per tonne diesel", key=f"{prefix}_cost_diesel", value=float(updated["cost"]["fuel_cost_eur_per_tonne_diesel"]), min_value=0.0)
        updated["cost"]["fuel_cost_eur_per_mwh_gas_fuel"] = st.number_input("Fuel cost EUR per MWh gas fuel", key=f"{prefix}_cost_gas", value=float(updated["cost"]["fuel_cost_eur_per_mwh_gas_fuel"]), min_value=0.0)
        updated["cost"]["carbon_price_eur_per_tco2"] = st.number_input("Carbon price EUR per tonne CO2", key=f"{prefix}_cost_carbon", value=float(updated["cost"]["carbon_price_eur_per_tco2"]), min_value=0.0)
        updated["cost"]["value_of_curtailment_eur_per_mwh"] = st.number_input("Value of curtailment EUR per MWh", key=f"{prefix}_cost_curtailment", value=float(updated["cost"]["value_of_curtailment_eur_per_mwh"]), min_value=0.0)
    with tabs[8]:
        for key, label in [
            ("fossil_generation_reduction", "Fossil generation reduction weight"),
            ("co2_reduction", "CO2 reduction weight"),
            ("curtailment_reduction", "Curtailment reduction weight"),
            ("peak_fossil_reduction", "Peak fossil reduction weight"),
            ("smr_utilisation_quality", "SMR utilisation quality weight"),
        ]:
            updated["scoring"][key] = st.number_input(label, key=f"{prefix}_{key}", value=float(updated["scoring"][key]), min_value=0.0, max_value=1.0)
    return updated


def run_and_store_presets(preset_keys: list[str]) -> None:
    tech_table = st.session_state["fossil_table"]
    results_dict, summary_df = run_multiple_scenario_presets(
        st.session_state["cleaned_df"],
        preset_keys,
        global_options={
            "base_assumptions": load_default_assumptions(),
            "tech_table": tech_table,
            "curtailment_df": st.session_state.get("curtailment_df"),
        },
    )
    st.session_state["scenario_results"] = results_dict
    st.session_state["summary_df"] = summary_df
    st.session_state["scenario_summary"] = summary_df
    st.session_state["fossil_by_technology"] = summary_df.attrs.get("fossil_by_technology", {})
    st.session_state["fossil_by_station"] = summary_df.attrs.get("fossil_by_station", {})
    st.session_state["reserve_results"] = summary_df.attrs.get("reserve_results", {})
    st.session_state["ramping_results"] = summary_df.attrs.get("ramping_results", {})
    st.session_state["grid_support_results"] = summary_df.attrs.get("grid_support_results", {})
    score_rows = []
    for preset_key, result_df in results_dict.items():
        local_score_df = result_df.attrs.get("score_df")
        if isinstance(local_score_df, pd.DataFrame) and not local_score_df.empty:
            row = local_score_df.iloc[-1].copy()
            row["scenario_key"] = preset_key
            score_rows.append(row.to_dict())
    st.session_state["score_df"] = pd.DataFrame(score_rows) if score_rows else pd.DataFrame()
    _update_official_vs_simulated()


def resample_hourly(df: pd.DataFrame) -> pd.DataFrame:
    resampled = df.set_index("timestamp").resample("1h").mean(numeric_only=True).reset_index()
    if "timestamp_end" in df.columns:
        resampled["timestamp_end"] = resampled["timestamp"] + pd.Timedelta(hours=1)
    return resampled


def render_plot(fig, plain_text: str) -> None:
    st.pyplot(fig)
    st.caption(SOURCE_CAPTION)
    render_explanation_panel("How to read this chart", plain_text)


def render_home() -> None:
    render_page_title("Home", "Start here to understand what the model does, what it answers, and what it does not claim to do.")
    render_info_box("What is CySMR-Flex?", "CySMR-Flex is a research tool that tests how Small Modular Reactors could operate in the Cyprus electricity system when solar and wind generation are high.")
    render_section_header("What question does the model answer?")
    cols = st.columns(4)
    prompts = [
        ("Fossil reduction", "Can SMRs reduce fossil generation?"),
        ("Operating mode", "Should SMRs operate constantly or flexibly?"),
        ("Storage role", "Does battery storage reduce curtailment?"),
        ("Future PV", "How does higher PV penetration affect system operation?"),
    ]
    for col, (title, text) in zip(cols, prompts):
        with col:
            render_info_box(title, text)
    render_section_header("How the model works")
    st.markdown("1. Load real Cyprus 2025 electricity data  \n2. Validate demand, PV, wind and conventional generation  \n3. Create a baseline picture of the system  \n4. Add SMR operating scenarios  \n5. Calculate fossil fuel, CO2 and curtailment  \n6. Compare scenarios and export results")
    render_info_box("How scenarios are used", "Predefined scenarios are locked so thesis results remain reproducible. Custom scenarios are exploratory and unlock the assumptions for manual testing.")
    render_warning_box("Important note", "The model is an operational energy-balance simulation. It does not perform nuclear safety analysis, licensing assessment, full market modelling, or transient grid stability analysis.")


def render_data_import() -> None:
    render_page_title("Data Import and Validation", "Load the Cyprus electricity data and check whether it is complete, consistent and suitable for simulation.")
    render_info_box("Required main file", "The preferred input is the full-year 2025 Cyprus electricity system file. This gives 15-minute values for demand, PV, wind and conventional generation.")
    render_info_box("Why validation matters", "Before running scenarios, the dataset must be checked for missing timestamps, duplicates, unrealistic values and correct time resolution.")
    render_info_box("Official 2025 RES/PV Curtailment Data", "Upload the official EAC/DSO 2025 curtailment PDF or the extracted CSV/Excel summary. This data is used to validate and quantify real RES/PV curtailment in Cyprus during 2025.")
    render_warning_box("Important curtailment note", IMPORTANT_WARNINGS["installed_capacity_not_direct"])
    render_info_box("Preferred curtailment source", IMPORTANT_WARNINGS["official_reports_preferred"])
    annual_candidates = list_annual_candidates(Path("data_raw"))
    detected_default = detect_primary_annual_file(Path("data_raw"))
    candidate_names = ["<None>"] + [path.name for path in annual_candidates]
    default_index = candidate_names.index(detected_default.name) if detected_default and detected_default.name in candidate_names else 0
    selected_candidate = st.selectbox("Annual system generation file from data_raw", candidate_names, index=default_index)
    annual_upload = st.file_uploader("Upload annual 2025 generation file", type=["xls", "xlsx"])
    secondary_uploads = st.file_uploader("Optional secondary validation files", type=["xls", "xlsx"], accept_multiple_files=True)
    curtailment_upload = st.file_uploader(
        "Upload CURTAILMENTS_2025.pdf or extracted curtailment summary",
        type=["pdf", "csv", "xlsx", "xls"],
        accept_multiple_files=False,
        help="On Streamlit Cloud, upload the official PDF or an extracted summary file directly from your browser session.",
    )
    if st.button("Parse annual 2025 system generation file", type="primary"):
        try:
            if annual_upload is not None:
                cleaned, metadata = parse_annual_generation_file(io.BytesIO(annual_upload.read()), filename=annual_upload.name)
            elif selected_candidate != "<None>":
                cleaned, metadata = parse_annual_generation_file(Path("data_raw") / selected_candidate)
            else:
                cleaned, metadata = parse_primary_annual_file_from_raw()
            save_clean_annual_dataset(cleaned)
            st.session_state["cleaned_df"] = cleaned
            st.session_state["annual_metadata"] = metadata
            st.session_state["validation"] = validation_summary(cleaned, file_type=metadata["file_type"], sheet_name=metadata["sheet_name"], source_file=metadata["source_file"])
            st.session_state["validation_df"] = pd.DataFrame(list(st.session_state["validation"].items()), columns=["Metric", "Value"])
            _update_balance_validation(cleaned)
            _update_official_curtailment_context()
            render_success_box("Parsing completed", "The annual Cyprus 2025 dataset was loaded and cleaned successfully.")
        except Exception as exc:
            render_warning_box("Parsing failed", f"Unable to parse the annual dataset. Technical message: {exc}")
    if secondary_uploads and st.button("Parse secondary validation files"):
        parsed = []
        for upload in secondary_uploads:
            frame, _ = parse_secondary_export_file(io.BytesIO(upload.read()), file_name=upload.name)
            parsed.append(frame)
        st.session_state["secondary_exports"] = merge_secondary_exports(parsed)
        render_success_box("Secondary validation files loaded", "Secondary export files were merged for supplementary review.")
    if curtailment_upload is not None and st.button("Parse curtailment validation file"):
        try:
            frame = parse_curtailment_file(io.BytesIO(curtailment_upload.read()), filename=curtailment_upload.name)
            st.session_state["curtailment_df"] = frame
            st.session_state["curtailment_meta"] = {
                "source_file": curtailment_upload.name,
                "warnings": frame.attrs.get("warnings", []),
                "parser_summary": frame.attrs.get("parser_summary", {}),
            }
            _update_official_curtailment_context()
            render_success_box("Official curtailment file loaded", f"{curtailment_upload.name} was parsed successfully.")
        except Exception as exc:
            render_warning_box("Curtailment parsing failed", f"Unable to parse the curtailment file. Technical message: {exc}")
    if st.session_state["cleaned_df"] is not None:
        summary = st.session_state["validation"]
        render_metric_row(
            [
                {"label": "Date range", "value": f"{summary['date_range_start'].date()} to {summary['date_range_end'].date()}"},
                {"label": "Number of records", "value": f"{summary['number_of_rows']:,}"},
                {"label": "Detected timestep", "value": str(summary["time_resolution_detected"])},
                {"label": "Validation confidence", "value": "High" if summary["number_of_rows"] >= 35000 else "Review", "color": "green" if summary["number_of_rows"] >= 35000 else "orange"},
            ]
        )
        display_dataframe(st.session_state["cleaned_df"].head(20), table_type="data_preview")
        display_dataframe(st.session_state["validation_df"], table_type="validation_summary")
        if st.session_state["balance_validation_summary"] is not None:
            b = st.session_state["balance_validation_summary"]
            render_section_header("System Balance Validation", "This checks whether measured conventional generation approximately equals electricity demand minus PV and wind.")
            render_metric_row(
                [
                    {"label": "Validation status", "value": b["validation_status"], "color": "green" if b["validation_status"] == "Good" else "orange"},
                    {"label": "Average balance difference", "value": f"{b['mean_difference_mw']:,.1f}", "unit": "MW"},
                    {"label": "Maximum absolute difference", "value": f"{b['max_absolute_difference_mw']:,.1f}", "unit": "MW"},
                    {"label": "Annual difference", "value": f"{b['annual_difference_mwh']:,.0f}", "unit": "MWh"},
                ]
            )
            render_explanation_panel("What this validation means", b["explanation"])
            render_plot(plot_system_balance_validation(st.session_state["balance_validation_df"].iloc[: 7 * 96]), "This view compares measured conventional generation against the residual demand that remains after PV and wind generation are subtracted.")
    if st.session_state["curtailment_df"] is not None:
        render_section_header("Official 2025 RES/PV Curtailment Data", "This section summarises the uploaded official or pre-extracted curtailment evidence.")
        render_warning_box("Official curtailment interpretation", OFFICIAL_CURTAILMENT_SUMMARY_NOTE)
        curtailment_summary = st.session_state["curtailment_summary"] or {}
        render_metric_row(
            [
                {"label": "Report days", "value": curtailment_summary.get("report_days", 0), "color": "red"},
                {"label": "Total estimated PV energy", "value": f"{curtailment_summary.get('total_estimated_pv_energy_mwh', 0):,.0f}", "unit": "MWh"},
                {"label": "Total curtailed PV energy", "value": f"{curtailment_summary.get('total_curtailed_pv_energy_mwh', 0):,.0f}", "unit": "MWh", "color": "red"},
                {"label": "Weighted curtailment rate", "value": f"{curtailment_summary.get('weighted_curtailment_rate_percent', 0):,.1f}", "unit": "%", "color": "red"},
            ]
        )
        render_metric_row(
            [
                {"label": "First report date", "value": curtailment_summary.get("first_date", "—")},
                {"label": "Last report date", "value": curtailment_summary.get("last_date", "—")},
                {"label": "Days above 50%", "value": curtailment_summary.get("days_above_50_percent", 0), "color": "orange"},
                {"label": "Days above 70%", "value": curtailment_summary.get("days_above_70_percent", 0), "color": "red"},
            ]
        )
        meta = st.session_state.get("curtailment_meta") or {}
        for warning in meta.get("warnings", []):
            render_warning_box("Curtailment parser warning", warning)
        display_dataframe(st.session_state["curtailment_df"].head(20), table_type="official_curtailment")


def render_baseline_analysis() -> None:
    render_page_title("Cyprus Baseline Analysis", "This page describes the real Cyprus electricity system before any SMR scenario is applied.")
    df = st.session_state["cleaned_df"]
    if df is None:
        st.info("Load and validate the annual dataset first.")
        return
    render_info_box("Baseline purpose", "This page describes the real Cyprus electricity system using the uploaded 2025 data. It shows how electricity demand is met by PV, wind and conventional generation before any SMR scenario is applied.")
    baseline_df = add_residual_load(df)
    kpis = calculate_baseline_kpis(df)
    metrics = [
        ("Total electricity demand", kpis["total_load_mwh"], "MWh"),
        ("PV generation", kpis["total_pv_mwh"], "MWh"),
        ("Wind generation", kpis["total_wind_mwh"], "MWh"),
        ("Conventional generation", kpis["total_conventional_mwh"], "MWh"),
        ("RES share", kpis["res_share_of_load_percent"], "%"),
        ("Peak demand", kpis["peak_load_mw"], "MW"),
        ("Minimum residual demand", kpis["minimum_residual_load_mw"], "MW"),
        ("Maximum evening ramp", kpis["average_evening_residual_ramp_mw"], "MW"),
    ]
    for chunk_start in range(0, len(metrics), 4):
        cols = st.columns(4)
        for col, (label, value, unit) in zip(cols, metrics[chunk_start: chunk_start + 4]):
            with col:
                render_kpi_card(label, f"{value:,.1f}" if unit in {"MW", "%"} else f"{value:,.0f}", unit)
    render_plot(plot_time_series(baseline_df, ["load_mw", "pv_mw", "wind_mw", "conventional_mw"], "Full-Year Cyprus Electricity Demand and Generation"), "This graph shows how electricity demand is met by PV generation, wind generation and conventional generation across the year.")
    render_plot(plot_average_daily_profile(baseline_df), "This graph shows the typical daily pattern. PV generation rises around midday and falls in the evening.")
    render_plot(plot_monthly_energy(baseline_df), "This graph shows how demand and generation vary by month.")
    render_plot(plot_duration_curve(baseline_df, "residual_load_mw", "Residual Demand Duration Curve"), "Residual demand is the electricity demand remaining after PV and wind generation. This is the part of demand that must be covered by SMRs, storage or fossil generation.")
    if st.session_state["balance_validation_df"] is not None:
        render_plot(plot_system_balance_validation(st.session_state["balance_validation_df"].iloc[: 7 * 96]), "This validation view compares measured conventional generation against calculated residual demand.")
    dt_hours = detect_time_resolution(df).dt_hours
    residual_ramps = calculate_ramps(baseline_df, "residual_load_mw", dt_hours)
    render_plot(plot_ramp_duration_curve(residual_ramps), "A ramp duration curve shows how often large increases or decreases in residual demand occur across the year.")
    evening_df = calculate_evening_ramps(baseline_df)
    if not evening_df.empty:
        render_plot(plot_evening_ramp_distribution(evening_df), "This distribution shows how strongly residual demand tends to increase during the evening transition period.")
    display_dataframe(monthly_summary(df), table_type="monthly_summary")
    display_dataframe(daily_statistics(df).head(31), table_type="daily_statistics")
    if st.session_state.get("res_capacity_assumptions") is not None and st.session_state.get("capacity_factor_summary") is not None:
        render_section_header("Installed RES Capacity and Capacity Factors", "This section places the measured 2025 generation dataset in the context of installed and approved renewable capacity assumptions.")
        render_warning_box("Capacity factor caution", "Do not calculate curtailment by subtracting accepted production from installed capacity. Capacity factor is a utilisation indicator, not a direct curtailment calculation.")
        render_explanation_panel(
            "Why installed capacity matters",
            "The yearly production dataset shows accepted generation after curtailment. The curtailment report provides official estimated curtailed RES/PV energy. Combining both allows the model to estimate available PV generation before curtailment and compare it with installed PV capacity.",
        )
        res_capacity = st.session_state["res_capacity_assumptions"]
        capacity_summary = st.session_state["capacity_factor_summary"]
        render_metric_row(
            [
                {"label": "Installed PV Capacity", "value": f"{capacity_summary.get('installed_pv_capacity_mw', 0):,.1f}", "unit": "MW", "color": "green"},
                {"label": "Installed Wind Capacity", "value": f"{capacity_summary.get('installed_wind_capacity_mw', 0):,.1f}", "unit": "MW", "color": "green"},
                {"label": "Accepted PV Generation", "value": f"{capacity_summary.get('accepted_pv_generation_mwh', 0):,.0f}", "unit": "MWh"},
                {"label": "Accepted Wind Generation", "value": f"{capacity_summary.get('accepted_wind_generation_mwh', 0):,.0f}", "unit": "MWh"},
            ]
        )
        render_metric_row(
            [
                {"label": "Official Curtailed RES/PV Energy", "value": f"{capacity_summary.get('official_curtailed_res_pv_mwh', 0):,.0f}" if pd.notna(capacity_summary.get("official_curtailed_res_pv_mwh")) else "—", "unit": "MWh", "color": "red"},
                {"label": "Estimated Available PV Generation", "value": f"{capacity_summary.get('estimated_available_pv_generation_mwh', 0):,.0f}" if pd.notna(capacity_summary.get("estimated_available_pv_generation_mwh")) else "—", "unit": "MWh"},
                {"label": "Accepted PV Capacity Factor", "value": f"{capacity_summary.get('accepted_pv_capacity_factor_percent', 0):,.1f}", "unit": "%", "color": "green"},
                {"label": "Accepted Wind Capacity Factor", "value": f"{capacity_summary.get('accepted_wind_capacity_factor_percent', 0):,.1f}", "unit": "%", "color": "green"},
            ]
        )
        if pd.notna(capacity_summary.get("estimated_available_pv_capacity_factor_percent")):
            render_kpi_card(
                "Estimated Available PV Capacity Factor",
                f"{capacity_summary.get('estimated_available_pv_capacity_factor_percent', 0):,.1f}",
                "%",
                color="orange",
            )
        display_dataframe(capacity_assumptions_to_dataframe(res_capacity), table_type="res_capacity")
        display_dataframe(pd.DataFrame([capacity_summary]), table_type="capacity_factors")
        render_plot(plot_res_capacity_breakdown(res_capacity), "Installed and approved capacity values are used for capacity-factor and scenario-context analysis, not direct curtailment calculation.")
        render_plot(plot_capacity_factor_comparison(pd.DataFrame([capacity_summary])), "Accepted PV capacity factor shows what the grid actually received after curtailment. Estimated available PV capacity factor shows what the PV fleet could have produced if the curtailed energy had been accepted.")
    if st.session_state["official_pv_validation_summary"] is not None:
        render_section_header("Official RES/PV Curtailment Validation", "This combines actual accepted PV generation from the 2025 production dataset with officially reported curtailed RES/PV energy.")
        render_warning_box("Curtailment method note", IMPORTANT_WARNINGS["installed_capacity_not_direct"])
        render_explanation_panel("Why this matters", "This combines the actual PV generation recorded in the 2025 production dataset with the official curtailed RES/PV energy reported by EAC/DSO. It gives a more realistic estimate of annual PV curtailment than comparing installed capacity with production.", technical_text=CURTAILMENT_METHOD_NOTE)
        official_summary = st.session_state["official_pv_validation_summary"]
        render_metric_row(
            [
                {"label": "Actual accepted PV generation", "value": f"{official_summary.get('actual_pv_generation_mwh', 0):,.0f}", "unit": "MWh", "color": "green"},
                {"label": "Official curtailed RES/PV energy", "value": f"{official_summary.get('official_curtailed_res_pv_mwh', 0):,.0f}", "unit": "MWh", "color": "red"},
                {"label": "Estimated available PV energy", "value": f"{official_summary.get('official_available_pv_mwh', 0):,.0f}", "unit": "MWh"},
                {"label": "Annual official RES/PV curtailment rate", "value": f"{official_summary.get('annual_official_curtailment_rate_percent', 0):,.1f}", "unit": "%", "color": "red"},
            ]
        )
        if st.session_state["curtailment_summary"] is not None:
            render_kpi_card("Number of curtailment report days", str(st.session_state["curtailment_summary"].get("report_days", 0)), color="orange")
            for bullet in interpret_official_curtailment(st.session_state["curtailment_summary"]):
                st.caption(f"- {bullet}")
        monthly_curtailment = st.session_state["curtailment_monthly_df"]
        if monthly_curtailment is not None and not monthly_curtailment.empty:
            render_plot(plot_monthly_curtailment(monthly_curtailment), "This chart shows when official RES/PV curtailment was most severe across the year, both in absolute energy and in percentage terms.")
            render_plot(plot_curtailment_daily_series(st.session_state["curtailment_df"]), "This chart shows the scale of curtailed RES/PV energy on the specific days for which official curtailment reports were issued.")
            display_dataframe(monthly_curtailment, table_type="monthly_curtailment")


def render_model_assumptions() -> None:
    render_page_title("Model Assumptions", "Review fixed assumptions for predefined scenarios or edit assumptions for a custom scenario.")
    mode = st.radio(
        "Assumption mode",
        ["View predefined scenario assumptions", "Edit custom assumptions"],
        horizontal=True,
    )
    category_keys = [key for key in SCENARIO_CATEGORIES if key != "custom"]
    if mode == "View predefined scenario assumptions":
        selected_preset = get_selected_preset()
        default_category = selected_preset["category_key"] if selected_preset["category_key"] in category_keys else category_keys[0]
        category_key = st.selectbox(
            "Select main scenario category",
            category_keys,
            index=category_keys.index(default_category),
            format_func=lambda key: SCENARIO_CATEGORIES[key]["display_name"],
        )
        st.caption(SCENARIO_CATEGORIES[category_key]["description"])
        presets = get_scenarios_for_category(category_key)
        preset_keys = [preset["key"] for preset in presets]
        selected_key = st.selectbox(
            "Select sub-scenario",
            preset_keys,
            index=0 if st.session_state["selected_preset_key"] not in preset_keys else preset_keys.index(st.session_state["selected_preset_key"]),
            format_func=lambda key: get_preset(key)["display_name"],
        )
        st.session_state["selected_preset_key"] = selected_key
        preset = get_preset(selected_key)
        render_preset_information_card(preset)
        render_info_box(
            "Locked predefined scenario",
            "This is a predefined scenario. Assumptions are locked to keep results reproducible. Select Custom Scenario or Copy to Custom to modify assumptions.",
        )
        render_preset_assumption_summary(preset)
        if st.button("Copy selected scenario to Custom"):
            copied = copy_preset_to_custom(selected_key)
            st.session_state["copied_custom_preset"] = copied
            st.session_state["custom_assumptions"] = apply_preset_to_config(copied, load_default_assumptions())
            render_success_box("Scenario copied", f"{preset['display_name']} was copied into the editable custom scenario workspace.")
    else:
        render_warning_box("Custom scenario warning", "Custom scenarios are exploratory. If used in thesis results, all assumptions must be documented.")
        working_assumptions = st.session_state["custom_assumptions"]
        working_assumptions = render_custom_assumption_editor(working_assumptions, prefix="assumption_editor")
        st.session_state["custom_assumptions"] = working_assumptions
        st.session_state["fossil_table"] = st.data_editor(st.session_state["fossil_table"], use_container_width=True, num_rows="dynamic")
        if st.button("Save Custom Assumptions"):
            save_json(working_assumptions, DEFAULT_ASSUMPTIONS_PATH)
            st.session_state["fossil_table"].to_csv(FOSSIL_ASSUMPTIONS_PATH, index=False)
            render_success_box("Custom assumptions saved", "The editable custom assumptions and fossil fleet table were written to disk.")
    render_section_header("Installed RES Capacity", "These capacity values are used for capacity-factor and plausibility checks. They are not used directly to calculate curtailment.")
    render_info_box(
        "Installed capacity context",
        "Installed capacity indicates maximum nominal capacity under standard conditions. It should not be compared directly to actual generation to calculate curtailment because PV and wind output depend on weather, irradiance, wind speed, availability and system losses.",
    )
    res_tab = st.tabs(["Installed RES Capacity"])[0]
    with res_tab:
        res = st.session_state["res_capacity_assumptions"]
        res.installed_pv_distribution_mw = st.number_input("Installed PV capacity - distribution system (MW)", value=float(res.installed_pv_distribution_mw), min_value=0.0)
        res.installed_wind_distribution_mw = st.number_input("Installed wind capacity - distribution system (MW)", value=float(res.installed_wind_distribution_mw), min_value=0.0)
        res.installed_wind_transmission_mw = st.number_input("Installed wind capacity - transmission system (MW)", value=float(res.installed_wind_transmission_mw), min_value=0.0)
        res.installed_biomass_distribution_mw = st.number_input("Installed biomass capacity - distribution system (MW)", value=float(res.installed_biomass_distribution_mw), min_value=0.0)
        res.approved_additional_res_distribution_mw = st.number_input("Additional approved RES capacity - distribution system (MW)", value=float(res.approved_additional_res_distribution_mw), min_value=0.0)
        res.total_installed_plus_approved_distribution_mw = st.number_input("Installed + approved RES capacity - distribution system (MW)", value=float(res.total_installed_plus_approved_distribution_mw), min_value=0.0)
        res.source_name = st.text_input("Source name", value=res.source_name)
        res.source_date = st.text_input("Source date", value=res.source_date)
        res.source_note = st.text_area("Source note", value=res.source_note)
        st.session_state["res_capacity_assumptions"] = res
        display_dataframe(capacity_assumptions_to_dataframe(res), table_type="res_capacity")
        if st.button("Save RES Capacity Assumptions"):
            assumptions = st.session_state["assumptions"]
            assumptions["res_capacity"] = asdict(res)
            save_res_capacity_assumptions(res)
            _update_official_curtailment_context()
            render_success_box("RES capacity assumptions saved", "Installed RES capacity assumptions were saved and the capacity-factor context was refreshed.")


def render_scenario_simulation() -> None:
    render_page_title("Scenario Simulation", "Select predefined thesis scenarios or create a custom scenario to test how SMRs interact with PV, wind, storage and fossil generation.")
    if st.session_state["cleaned_df"] is None:
        st.info("Load and validate the annual dataset first.")
        return
    render_info_box("Scenario framework", "Predefined scenarios use fixed assumptions so results are reproducible. Custom scenarios unlock all assumptions for exploratory testing.")
    selection_mode = st.radio(
        "Scenario selection mode",
        ["Single scenario", "All scenarios in selected category", "Multiple selected scenarios", "Core thesis scenarios", "Custom scenario"],
    )
    category_keys = [key for key in SCENARIO_CATEGORIES if key != "custom"]
    if selection_mode == "Single scenario":
        selected_preset = get_selected_preset()
        default_category = selected_preset["category_key"] if selected_preset["category_key"] in category_keys else category_keys[0]
        category_key = st.selectbox("Select main scenario category", category_keys, index=category_keys.index(default_category), format_func=lambda key: SCENARIO_CATEGORIES[key]["display_name"])
        presets = get_scenarios_for_category(category_key)
        preset_keys = [preset["key"] for preset in presets]
        selected_key = st.selectbox("Select sub-scenario", preset_keys, index=0 if st.session_state["selected_preset_key"] not in preset_keys else preset_keys.index(st.session_state["selected_preset_key"]), format_func=lambda key: get_preset(key)["display_name"])
        st.session_state["selected_preset_key"] = selected_key
        preset = get_preset(selected_key)
        render_preset_information_card(preset)
        render_preset_assumption_summary(preset)
        render_info_box("Locked preset assumptions", "This is a predefined scenario. Assumptions are locked to keep results reproducible.")
        if st.button("Run Selected Scenario", type="primary"):
            run_and_store_presets([selected_key])
            render_success_box("Scenario run complete", f"{preset['display_name']} was simulated successfully.")
        if st.button("Copy selected scenario to Custom", key="simulation_copy_to_custom"):
            copied = copy_preset_to_custom(selected_key)
            st.session_state["copied_custom_preset"] = copied
            st.session_state["custom_assumptions"] = apply_preset_to_config(copied, load_default_assumptions())
            render_success_box("Scenario copied", f"{preset['display_name']} is now available in the Custom scenario mode.")
    elif selection_mode == "All scenarios in selected category":
        category_key = st.selectbox("Select main scenario category", category_keys, format_func=lambda key: SCENARIO_CATEGORIES[key]["display_name"], key="run_category")
        render_info_box("Category description", SCENARIO_CATEGORIES[category_key]["description"])
        category_df = pd.DataFrame(
            [
                {
                    "Scenario": preset["display_name"],
                    "Purpose": preset["purpose"],
                    "Confidence": preset["confidence_level"],
                    "Measured or Simulated": preset["measured_or_simulated"],
                }
                for preset in get_scenarios_for_category(category_key)
            ]
        )
        display_dataframe(category_df, table_type="scenario_definitions")
        if st.button("Run All Scenarios in Selected Category", type="primary"):
            run_and_store_presets(SCENARIO_CATEGORIES[category_key]["scenario_keys"])
            render_success_box("Category run complete", f"All scenarios in {SCENARIO_CATEGORIES[category_key]['display_name']} were simulated.")
    elif selection_mode == "Multiple selected scenarios":
        options = get_all_preset_options()
        option_map = {label: key for key, label in options}
        labels = list(option_map)
        if "multi_selected_scenarios" not in st.session_state:
            st.session_state["multi_selected_scenarios"] = []
        selected_labels = st.multiselect("Select scenarios to run together", labels, key="multi_selected_scenarios")
        render_info_box("Comparison purpose", "Running several scenarios together allows direct comparison of fossil generation, curtailment, CO2 emissions and SMR utilisation.")
        cols = st.columns(4)
        if cols[0].button("Select Core Thesis Scenarios"):
            st.session_state["multi_selected_scenarios"] = [label for label, key in option_map.items() if key in CORE_THESIS_SCENARIOS]
        if cols[1].button("Select All"):
            st.session_state["multi_selected_scenarios"] = labels
        if cols[2].button("Clear Selection"):
            st.session_state["multi_selected_scenarios"] = []
        if cols[3].button("Run Selected Multiple Scenarios", type="primary"):
            selected_keys = [option_map[label] for label in st.session_state.get("multi_selected_scenarios", [])]
            if not selected_keys:
                render_warning_box("No scenarios selected", "Select at least one scenario before running the multiple-scenario comparison.")
            else:
                progress = st.progress(0.0)
                status = st.empty()
                for idx, label in enumerate(st.session_state.get("multi_selected_scenarios", []), start=1):
                    status.write(f"Preparing {label}")
                    progress.progress(idx / max(len(st.session_state.get('multi_selected_scenarios', [])), 1))
                run_and_store_presets(selected_keys)
                progress.empty()
                status.empty()
                render_success_box("Multi-scenario run complete", f"{len(selected_keys)} scenarios were simulated successfully.")
    elif selection_mode == "Core thesis scenarios":
        render_info_box("Core thesis scenarios", "These are the main scenarios recommended for the thesis results chapter.")
        display_dataframe(
            pd.DataFrame(
                [{"Scenario": get_preset(key)["display_name"], "Purpose": get_preset(key)["purpose"]} for key in CORE_THESIS_SCENARIOS]
            ),
            table_type="scenario_definitions",
        )
        if st.button("Run Core Thesis Scenarios", type="primary"):
            run_and_store_presets(CORE_THESIS_SCENARIOS)
            render_success_box("Core scenarios complete", "The recommended core thesis scenarios were simulated successfully.")
    else:
        render_warning_box("Custom scenario warning", "Custom scenarios are exploratory. If used in thesis results, all assumptions must be documented.")
        copied_preset = st.session_state.get("copied_custom_preset")
        default_name = copied_preset["display_name"] if copied_preset else "Custom Scenario - User-defined Assumptions"
        custom_name = st.text_input("Custom scenario name", value=default_name)
        st.session_state["custom_assumptions"] = render_custom_assumption_editor(st.session_state["custom_assumptions"], prefix="simulation_custom")
        st.session_state["fossil_table"] = st.data_editor(st.session_state["fossil_table"], use_container_width=True, num_rows="dynamic", key="simulation_custom_fossil_table")
        if st.button("Run Custom Scenario", type="primary"):
            custom_preset = copy_preset_to_custom(st.session_state["selected_preset_key"]) if copied_preset else get_preset("CUSTOM_USER_DEFINED")
            custom_preset["display_name"] = custom_name
            custom_preset["short_name"] = custom_name
            custom_preset["notes"] = "Custom scenario run with user-edited assumptions."
            assumptions = st.session_state["custom_assumptions"]
            custom_preset["pv_multiplier"] = float(assumptions["simulation"]["pv_multiplier"])
            custom_preset["wind_multiplier"] = float(assumptions["simulation"]["wind_multiplier"])
            custom_preset["load_multiplier"] = float(assumptions["simulation"]["load_multiplier"])
            custom_preset["res_input_basis"] = str(assumptions["simulation"].get("res_input_basis", "accepted"))
            custom_preset["smr_modules"] = int(assumptions["smr"]["default_modules"])
            custom_preset["smr_module_mw"] = float(assumptions["smr"]["module_mw"])
            custom_preset["smr_capacity_mw"] = custom_preset["smr_modules"] * custom_preset["smr_module_mw"]
            custom_preset["smr_enabled"] = custom_preset["smr_modules"] > 0
            custom_preset["smr_min_output_fraction"] = float(assumptions["smr"]["min_output_fraction"])
            custom_preset["smr_ramp_rate_fraction_per_hour"] = float(assumptions["smr"]["ramp_rate_fraction_per_hour"])
            custom_preset["smr_availability_mode"] = str(assumptions["smr"].get("availability_mode", "none"))
            custom_preset["smr_availability_factor"] = float(assumptions["smr"].get("availability_factor", 0.95))
            custom_preset["battery_enabled"] = float(assumptions["battery"]["energy_mwh"]) > 0
            custom_preset["battery_power_mw"] = float(assumptions["battery"]["power_mw"])
            custom_preset["battery_energy_mwh"] = float(assumptions["battery"]["energy_mwh"])
            custom_preset["battery_inverter_mode"] = str(assumptions["battery"].get("battery_inverter_mode", "energy_only"))
            custom_preset["flexible_demand_enabled"] = bool(assumptions["flexible_demand"]["enabled"])
            custom_preset["flexible_demand_type"] = str(assumptions["flexible_demand"]["demand_type"])
            custom_preset["flexible_demand_capacity_mw"] = float(assumptions["flexible_demand"]["capacity_mw"])
            custom_preset["fossil_model_mode"] = str(assumptions["fossil"]["mode"])
            custom_preset["cost_context_enabled"] = bool(assumptions["cost"]["enabled"])
            result_df, summary_row = run_scenario_preset(
                st.session_state["cleaned_df"],
                custom_preset,
                global_options={"base_assumptions": assumptions, "tech_table": st.session_state["fossil_table"], "curtailment_df": st.session_state.get("curtailment_df")},
            )
            result_df.attrs["scenario_preset"] = custom_preset
            summary_df = pd.DataFrame([summary_row])
            summary_df.attrs["fossil_by_technology"] = {"CUSTOM_USER_DEFINED": result_df.attrs.get("fossil_by_technology", pd.DataFrame())}
            summary_df.attrs["fossil_by_station"] = {"CUSTOM_USER_DEFINED": result_df.attrs.get("fossil_by_station", pd.DataFrame())}
            summary_df.attrs["reserve_results"] = {"CUSTOM_USER_DEFINED": result_df.attrs.get("reserve_summary", {})}
            summary_df.attrs["ramping_results"] = {"CUSTOM_USER_DEFINED": result_df.attrs.get("ramping_summary", {})}
            summary_df.attrs["grid_support_results"] = {"CUSTOM_USER_DEFINED": result_df.attrs.get("grid_support_summary", {})}
            summary_df.attrs["assumptions_used_df"] = pd.DataFrame([{
                "scenario_key": "CUSTOM_USER_DEFINED",
                "scenario_id": summary_row["scenario_id"],
                "scenario_name": summary_row["scenario_name"],
                "scenario_category": summary_row["scenario_category"],
                "measured_or_simulated": summary_row["measured_or_simulated"],
                "confidence_level": summary_row["confidence_level"],
                "res_input_basis": summary_row["res_input_basis"],
                "pv_multiplier": summary_row["pv_multiplier"],
                "wind_multiplier": summary_row["wind_multiplier"],
                "load_multiplier": summary_row["load_multiplier"],
                "smr_modules": summary_row["smr_modules"],
                "smr_capacity_mw": summary_row["smr_capacity_mw"],
                "smr_operation_mode": summary_row["smr_operation_mode"],
                "smr_min_output_fraction": summary_row["smr_min_output_fraction"],
                "smr_ramp_rate_fraction_per_hour": summary_row["smr_ramp_rate_fraction_per_hour"],
                "smr_availability_mode": summary_row["smr_availability_mode"],
                "smr_availability_factor": summary_row["smr_availability_factor"],
                "battery_enabled": summary_row["battery_enabled"],
                "battery_power_mw": summary_row["battery_power_mw"],
                "battery_energy_mwh": summary_row["battery_energy_mwh"],
                "battery_inverter_mode": summary_row["battery_inverter_mode"],
                "flexible_demand_enabled": summary_row["flexible_demand_enabled"],
                "flexible_demand_type": summary_row["flexible_demand_type"],
                "flexible_demand_capacity_mw": summary_row["flexible_demand_capacity_mw"],
                "fossil_model_mode": summary_row["fossil_model_mode"],
                "timestamp_run": summary_row["timestamp_run"],
            }])
            summary_df.attrs["scenario_definitions_df"] = pd.DataFrame([{
                "scenario_key": "CUSTOM_USER_DEFINED",
                "scenario_id": summary_row["scenario_id"],
                "scenario_name": summary_row["scenario_name"],
                "scenario_short_name": summary_row["scenario_short_name"],
                "scenario_category": summary_row["scenario_category"],
                "purpose": custom_preset["purpose"],
                "measured_or_simulated": summary_row["measured_or_simulated"],
                "confidence_level": summary_row["confidence_level"],
            }])
            st.session_state["scenario_results"] = {"CUSTOM_USER_DEFINED": result_df}
            st.session_state["summary_df"] = summary_df
            st.session_state["scenario_summary"] = summary_df
            st.session_state["fossil_by_technology"] = summary_df.attrs["fossil_by_technology"]
            st.session_state["fossil_by_station"] = summary_df.attrs["fossil_by_station"]
            st.session_state["reserve_results"] = summary_df.attrs["reserve_results"]
            st.session_state["ramping_results"] = summary_df.attrs["ramping_results"]
            st.session_state["grid_support_results"] = summary_df.attrs["grid_support_results"]
            st.session_state["score_df"] = result_df.attrs.get("score_df", pd.DataFrame())
            _update_official_vs_simulated()
            render_success_box("Custom scenario complete", f"{custom_name} was simulated successfully.")
    if st.session_state["summary_df"] is not None:
        scenario_names = st.session_state["summary_df"]["scenario_name"].tolist() if "scenario_name" in st.session_state["summary_df"].columns else []
        render_info_box(
            "Scenario run summary",
            (
                f"Scenarios run: {len(scenario_names)}  \n"
                f"Scenario names: {', '.join(scenario_names)}  \n"
                f"Data date range: {st.session_state['validation']['date_range_start']} to {st.session_state['validation']['date_range_end']}"
            ),
        )
        render_explanation_panel("How to read this table", "Lower fossil generation means less electricity supplied by fossil plants. Lower curtailment means more renewable electricity is used instead of wasted.")
        display_dataframe(st.session_state["summary_df"], table_type="scenario_summary")
        for metric in ["total_fossil_mwh", "total_curtailment_mwh", "total_co2_tonnes", "total_smr_mwh", "res_utilisation_percent", "smr_utilisation_percent"]:
            if metric in st.session_state["summary_df"].columns:
                render_plot(plot_kpi_bar(st.session_state["summary_df"], metric), "This comparison chart shows how the selected scenarios perform against the chosen annual indicator.")
        findings = identify_best_scenarios(st.session_state["summary_df"])
        display_dataframe(
            pd.DataFrame(
                {
                    "Comparison area": ["Best scenario for fossil reduction", "Best scenario for curtailment reduction", "Best scenario for CO2 reduction", "Best overall balance"],
                    "Scenario": [findings.get("fossil_reduction"), findings.get("curtailment"), findings.get("co2"), findings.get("overall_balance")],
                }
            ),
            table_type="ranking",
        )
        for note in generate_plain_language_findings(st.session_state["summary_df"]):
            st.caption(f"- {note}")
        chosen = st.selectbox(
            "Scenario for detailed dispatch plot",
            list(st.session_state["scenario_results"].keys()),
            format_func=lambda key: st.session_state["summary_df"].set_index("scenario_key").loc[key, "scenario_name"] if "scenario_key" in st.session_state["summary_df"].columns and key in st.session_state["summary_df"]["scenario_key"].values else key,
        )
        result_df = st.session_state["scenario_results"][chosen]
        render_plot(plot_dispatch_period(result_df.iloc[: 7 * 96], "Dispatch Behaviour During Selected Period"), "This plot shows how electricity demand, PV generation, wind generation, SMR generation, fossil generation required, battery behaviour and flexible demand interact over time.")
        dataframe = st.session_state["summary_df"]
        st.download_button("Download scenario summary CSV", dataframe.to_csv(index=False).encode("utf-8"), file_name="scenario_summary.csv")


def render_sensitivity_analysis() -> None:
    render_page_title("Sensitivity Analysis", "Check whether the main conclusions change when key assumptions are varied.")
    if st.session_state["cleaned_df"] is None:
        st.info("Load and validate the annual dataset first.")
        return
    modules = st.multiselect("SMR module counts", [2, 4, 6], default=[2, 4, 6])
    min_outputs = st.multiselect("Minimum output fractions", [0.2, 0.3, 0.5], default=[0.2, 0.3, 0.5])
    ramp_rates = st.multiselect("Ramp rate fractions per hour", [0.1, 0.2, 0.5], default=[0.1, 0.2, 0.5])
    pv_cases = st.multiselect("PV multipliers", [1.0, 1.25, 1.5, 2.0], default=[1.0, 1.25, 1.5, 2.0])
    battery_cases = st.multiselect("Battery sizes", ["none", "50/200", "100/400", "200/800"], default=["none", "100/400"])
    battery_map = {"none": {"power_mw": 0, "energy_mwh": 0}, "50/200": {"power_mw": 50, "energy_mwh": 200}, "100/400": {"power_mw": 100, "energy_mwh": 400}, "200/800": {"power_mw": 200, "energy_mwh": 800}}
    smr, battery, fossil_assumptions, tech_table, availability, flexible, reserve, cost, scoring = build_configs()
    if st.button("Run sensitivity analysis", type="primary"):
        grid = {
            "modules": modules,
            "min_output_fractions": min_outputs,
            "ramp_rates": ramp_rates,
            "battery_sizes": [battery_map[item] for item in battery_cases],
            "pv_multipliers": pv_cases,
            "module_mw": smr.module_mw,
            "allow_module_shutdown": smr.allow_module_shutdown,
            "round_trip_efficiency": battery.round_trip_efficiency,
            "initial_soc_fraction": battery.initial_soc_fraction,
            "min_soc_fraction": battery.min_soc_fraction,
            "max_soc_fraction": battery.max_soc_fraction,
            "availability_config": availability,
            "flexible_config": flexible,
            "reserve_options": reserve,
            "grid_support_options": {
                "battery_inverter_mode": st.session_state["assumptions"]["battery"].get("battery_inverter_mode", "energy_only"),
                "grid_support_reserve_fraction": st.session_state["assumptions"]["battery"].get("grid_support_reserve_fraction", 0.20),
                "grid_forming_support_fraction": st.session_state["assumptions"]["battery"].get("grid_forming_support_fraction", 0.50),
                "black_start_capable": st.session_state["assumptions"]["battery"].get("black_start_capable", False),
                "synthetic_inertia_enabled": st.session_state["assumptions"]["battery"].get("synthetic_inertia_enabled", False),
            },
            "cost_config": cost,
            "score_weights": scoring,
        }
        st.session_state["sensitivity_df"] = run_sensitivity_grid(st.session_state["cleaned_df"], grid, fossil_assumptions["mode"], fossil_assumptions, tech_table)
        render_success_box("Sensitivity complete", "Sensitivity analysis results were generated.")
    if st.session_state["sensitivity_df"] is not None and not st.session_state["sensitivity_df"].empty:
        display_dataframe(st.session_state["sensitivity_df"], table_type="sensitivity")
        render_plot(plot_sensitivity_scatter_or_heatmap(st.session_state["sensitivity_df"]), "This chart shows how changing SMR size, battery size and PV case shifts fossil reduction outcomes.")


def render_results_dashboard() -> None:
    render_page_title("Results Dashboard", "Compare scenarios, read the main findings, and review the system-level indicators under the selected assumptions.")
    summary_df = st.session_state["summary_df"]
    if summary_df is None or summary_df.empty:
        st.info("No scenario results are available yet. Go to Scenario Simulation and run one or more scenarios.")
        return
    scenario_name_map = {row["scenario_key"]: row["scenario_name"] for _, row in summary_df.iterrows()}
    available_keys = list(st.session_state["scenario_results"].keys())
    render_section_header("Results Overview", "This section summarises what has been loaded and what scenario results are currently being compared.")
    control_cols = st.columns(5)
    with control_cols[0]:
        display_keys = st.multiselect("Scenarios to display", available_keys, default=available_keys, format_func=lambda key: scenario_name_map.get(key, key))
    with control_cols[1]:
        reference_key = st.selectbox("Reference scenario", available_keys, index=0 if "S1_RES_FOSSIL_REFERENCE" not in available_keys else available_keys.index("S1_RES_FOSSIL_REFERENCE"), format_func=lambda key: scenario_name_map.get(key, key))
    with control_cols[2]:
        highlight_default = min(available_keys, key=lambda key: summary_df.set_index("scenario_key").loc[key, "total_fossil_mwh"])
        highlight_key = st.selectbox("Scenario to highlight", available_keys, index=available_keys.index(highlight_default), format_func=lambda key: scenario_name_map.get(key, key))
    with control_cols[3]:
        annual_units = st.selectbox("Chart value units", ["Auto", "MWh", "GWh"], index=0)
    with control_cols[4]:
        show_methodology_captions = st.checkbox("Show methodology captions", value=True)
        show_technical = st.checkbox("Show technical columns", value=False)
    if not display_keys:
        st.info("Select at least one already-run scenario to display on the dashboard.")
        return
    filtered_summary = summary_df[summary_df["scenario_key"].isin(display_keys)].copy()
    divisor, unit_label = annual_unit_settings(filtered_summary, "MWh" if annual_units == "Auto" else annual_units)
    render_metric_row(
        [
            {"label": "Scenarios Compared", "value": len(display_keys), "color": "blue"},
            {"label": "Data Period", "value": f"{pd.to_datetime(st.session_state['validation']['date_range_start']).strftime('%d/%m/%Y')} - {pd.to_datetime(st.session_state['validation']['date_range_end']).strftime('%d/%m/%Y')}", "color": "blue"},
            {"label": "Time Resolution", "value": str(st.session_state["validation"]["time_resolution_detected"]), "color": "blue"},
            {"label": "Curtailment Data", "value": "Loaded" if st.session_state.get("curtailment_summary") else "Not Loaded", "color": "green" if st.session_state.get("curtailment_summary") else "orange"},
            {"label": "RES Capacity Data", "value": "Loaded / Default Assumptions" if st.session_state.get("res_capacity_assumptions") else "Not Loaded", "color": "green" if st.session_state.get("res_capacity_assumptions") else "orange"},
        ]
    )
    render_info_box("Measured versus simulated", "These results are calculated from the selected scenario assumptions. Measured baseline scenarios and simulated scenarios should be interpreted differently.")

    render_section_header("Main Findings", "Automatic interpretation of the scenario results under the selected assumptions.")
    render_info_box("Main Interpretation", "<br>".join(generate_dashboard_findings(filtered_summary, st.session_state.get("curtailment_summary"))))

    render_section_header("Scenario Comparison Table", "This table compares the main outputs for each scenario.")
    render_info_box("How to read this table", "Lower fossil generation and lower curtailment are generally favourable, but results must be interpreted together with SMR utilisation, system flexibility and scenario assumptions.")
    primary_table = filtered_summary[
        [
            "scenario_id",
            "scenario_name",
            "measured_or_simulated",
            "confidence_level",
            "pv_case_label",
            "smr_capacity_mw",
            "battery_energy_mwh",
            "battery_inverter_mode",
            "flexible_demand_type",
            "total_fossil_mwh",
            "total_curtailment_mwh",
            "total_co2_tonnes",
            "res_utilisation_percent",
            "smr_utilisation_percent",
            "minimum_reserve_margin_percent",
            "minimum_synchronous_support_share_percent",
        ]
    ].copy()
    display_dataframe(primary_table, table_type="dashboard_primary")
    with st.expander("Show full technical results table"):
        display_dataframe(filtered_summary if show_technical else filtered_summary.drop(columns=["assumptions_used"], errors="ignore"), table_type="scenario_summary")

    render_section_header("Key Performance Indicator Cards", "These cards compare the highlighted scenario against the selected reference scenario.")
    reference_row = summary_df.set_index("scenario_key").loc[reference_key]
    highlight_row = summary_df.set_index("scenario_key").loc[highlight_key]
    render_metric_row(
        [
            {"label": "Fossil generation reduction vs reference", "value": f"{reference_row['total_fossil_mwh'] - highlight_row['total_fossil_mwh']:,.0f}", "unit": unit_label if divisor == 1 else "GWh", "help_text": "Fossil generation reduction shows how much less electricity must be supplied by fossil units compared with the reference case.", "color": "green" if highlight_row["total_fossil_mwh"] <= reference_row["total_fossil_mwh"] else "red"},
            {"label": "CO2 reduction vs reference", "value": f"{reference_row['total_co2_tonnes'] - highlight_row['total_co2_tonnes']:,.0f}", "unit": "tCO2", "help_text": "Estimated CO2 reduction shows how much lower remaining fossil emissions are than in the reference case.", "color": "green" if highlight_row["total_co2_tonnes"] <= reference_row["total_co2_tonnes"] else "red"},
            {"label": "Curtailment change vs reference", "value": f"{highlight_row['total_curtailment_mwh'] - reference_row['total_curtailment_mwh']:,.0f}", "unit": unit_label if divisor == 1 else "GWh", "help_text": "Curtailment change shows whether the highlighted scenario wastes more or less renewable electricity than the reference case.", "color": "green" if highlight_row["total_curtailment_mwh"] <= reference_row["total_curtailment_mwh"] else "red"},
            {"label": "RES utilisation", "value": f"{highlight_row['res_utilisation_percent']:,.1f}", "unit": "%", "help_text": "This shows the share of available PV and wind that is actually used by the system.", "color": "green"},
            {"label": "SMR generation share", "value": f"{highlight_row.get('smr_share_percent', 0):,.1f}", "unit": "%", "help_text": "This shows the share of electricity demand supplied by SMR generation under the selected assumptions.", "color": "purple"},
            {"label": "Peak fossil requirement", "value": f"{highlight_row['peak_fossil_needed_mw']:,.1f}", "unit": "MW", "help_text": "This is the highest remaining fossil generation requirement during the year.", "color": "orange"},
        ]
    )

    render_section_header("Scenario Comparison Charts", "The charts below highlight the most important differences between the selected scenarios.")
    render_plot(plot_fossil_generation_comparison(filtered_summary, divisor, unit_label), "Lower values indicate less remaining dependence on fossil generation." if show_methodology_captions else "")
    render_plot(plot_curtailment_comparison(filtered_summary, divisor, unit_label), "Lower values indicate less renewable generation that must be curtailed." if show_methodology_captions else "")
    render_plot(plot_co2_comparison(filtered_summary), "Lower values indicate lower indicative fossil CO2 emissions." if show_methodology_captions else "")
    render_plot(plot_generation_mix_stacked(filtered_summary, divisor, unit_label), "This stacked chart shows how the annual electricity balance shifts across PV, wind, SMR, fossil and storage contributions." if show_methodology_captions else "")
    render_plot(plot_fossil_reduction_vs_curtailment_scatter(filtered_summary), "This chart helps show trade-offs between lowering fossil dependence and limiting curtailment." if show_methodology_captions else "")
    if "res_utilisation_percent" in filtered_summary.columns:
        render_plot(plot_res_utilisation_comparison(filtered_summary), "Higher values indicate more of the available PV and wind is used by the system." if show_methodology_captions else "")
    if "smr_utilisation_percent" in filtered_summary.columns and (filtered_summary["smr_enabled"] == True).any():
        render_plot(plot_smr_utilisation_comparison(filtered_summary[filtered_summary["smr_enabled"] == True]), "SMR utilisation helps show whether the selected SMR size is well matched to the system." if show_methodology_captions else "")

    if st.session_state.get("capacity_factor_summary") is not None:
        render_section_header("Official RES/PV Curtailment Context", "This section connects the scenario results with the scale of the real 2025 RES/PV curtailment issue.")
        capacity_summary = st.session_state["capacity_factor_summary"]
        if st.session_state.get("curtailment_summary"):
            render_metric_row(
                [
                    {"label": "Official Curtailed RES/PV Energy", "value": f"{capacity_summary.get('official_curtailed_res_pv_mwh', 0):,.0f}", "unit": "MWh", "color": "red"},
                    {"label": "Accepted PV Generation", "value": f"{capacity_summary.get('accepted_pv_generation_mwh', 0):,.0f}", "unit": "MWh", "color": "green"},
                    {"label": "Estimated Available PV Generation", "value": f"{capacity_summary.get('estimated_available_pv_generation_mwh', 0):,.0f}", "unit": "MWh"},
                    {"label": "Official RES/PV Curtailment Rate", "value": f"{capacity_summary.get('official_res_pv_curtailment_rate_percent', 0):,.1f}", "unit": "%", "color": "red"},
                    {"label": "Accepted PV Capacity Factor", "value": f"{capacity_summary.get('accepted_pv_capacity_factor_percent', 0):,.1f}", "unit": "%", "color": "green"},
                    {"label": "Estimated Available PV Capacity Factor", "value": f"{capacity_summary.get('estimated_available_pv_capacity_factor_percent', 0):,.1f}", "unit": "%", "color": "orange"},
                ]
            )
            render_explanation_panel("What this means", "Accepted PV capacity factor shows what the grid actually received after curtailment. Available PV capacity factor estimates what the PV fleet could have produced if the curtailed energy had been accepted.")
            render_warning_box("Comparison scope", "Official curtailment and simulated curtailment are not identical concepts unless the scenario is calibrated to reproduce actual 2025 operation. This comparison shows the scale of the real curtailment issue.")
            compare_df = st.session_state["official_vs_simulated_curtailment_df"]
            if compare_df is not None and not compare_df.empty:
                render_plot(plot_official_vs_simulated_curtailment(compare_df), "Official curtailment is shown as a reference scale beside the simulated scenario curtailment totals." if show_methodology_captions else "")
                display_dataframe(compare_df, table_type="official_vs_simulated")
        else:
            st.info("Upload CURTAILMENTS_2025.pdf or the extracted curtailment summary to calculate estimated available PV and the official RES/PV curtailment rate.")

    render_section_header("Detailed Dispatch Viewer", "Use the controls below to inspect how the highlighted scenario behaves during a selected period.")
    result_df = st.session_state["scenario_results"][highlight_key]
    min_date = pd.to_datetime(result_df["timestamp"]).min().date()
    max_date = pd.to_datetime(result_df["timestamp"]).max().date()
    quick_period = st.selectbox("Quick period preset", ["First week of January", "Highest curtailment day", "Highest demand day", "Highest PV day", "Custom date range"])
    if quick_period == "First week of January":
        start_date = min_date
        end_date = min(max_date, min_date + timedelta(days=6))
    else:
        metric_col = {"Highest curtailment day": "curtailment_mw", "Highest demand day": "load_mw", "Highest PV day": "pv_mw"}.get(quick_period)
        if metric_col and metric_col in result_df.columns:
            target_day = pd.to_datetime(result_df.loc[result_df[metric_col].idxmax(), "timestamp"]).date()
            start_date = target_day
            end_date = target_day
        else:
            selected_dates = st.date_input("Custom date range", value=(min_date, min(max_date, min_date + timedelta(days=6))), min_value=min_date, max_value=max_date)
            if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
                start_date, end_date = selected_dates
            else:
                start_date, end_date = min_date, min(max_date, min_date + timedelta(days=6))
    detailed_df = result_df[(pd.to_datetime(result_df["timestamp"]).dt.date >= start_date) & (pd.to_datetime(result_df["timestamp"]).dt.date <= end_date)]
    render_plot(plot_dispatch_period(detailed_df, "Dispatch Behaviour for Selected Period"), "This graph shows how demand is met during the selected period. It helps illustrate whether SMR output is constant, load-following, or supported by storage." if show_methodology_captions else "")
    if "battery_soc_mwh" in result_df.columns and result_df["battery_soc_mwh"].sum() > 0:
        render_plot(plot_battery_soc(detailed_df), "This graph shows how the battery fills and empties across the selected period." if show_methodology_captions else "")

    render_section_header("Ramping and Flexibility Indicators", "These indicators show how quickly generation must increase or decrease.")
    ramp_df = pd.DataFrame([st.session_state["ramping_results"][k] | {"scenario": scenario_name_map.get(k, k)} for k in display_keys if k in st.session_state["ramping_results"]]) if st.session_state["ramping_results"] else pd.DataFrame()
    if not ramp_df.empty:
        display_dataframe(ramp_df, table_type="ramping")
        if "fossil_ramp_requirement_mw" in ramp_df.columns:
            render_info_box("Ramping interpretation", "Load-following SMRs and batteries may reduce the ramping burden on fossil plants during rapid net-demand changes.")
    reserve_df = pd.DataFrame([st.session_state["reserve_results"][k] | {"scenario": scenario_name_map.get(k, k)} for k in display_keys if k in st.session_state["reserve_results"]]) if st.session_state["reserve_results"] else pd.DataFrame()
    if not reserve_df.empty:
        display_dataframe(reserve_df, table_type="reserve")
        render_plot(plot_reserve_margin(result_df), "Load-following SMRs and batteries may reduce the ramping burden on fossil plants and improve operational flexibility." if show_methodology_captions else "")

    render_section_header("Grid Support / Reserve / N-1 Indicators", "These are screening-level operational indicators for adequacy, contingency size, and synchronous-equivalent support.")
    grid_support_df = pd.DataFrame([st.session_state["grid_support_results"][k] | {"scenario": scenario_name_map.get(k, k)} for k in display_keys if k in st.session_state.get("grid_support_results", {})]) if st.session_state.get("grid_support_results") else pd.DataFrame()
    if not grid_support_df.empty:
        display_dataframe(grid_support_df, table_type="grid_support")
        if "synchronous_support_share_percent" in result_df.columns:
            render_plot(plot_synchronous_support(detailed_df), "This screening plot shows how much synchronous-equivalent support remains after adding SMR output and any grid-forming BESS contribution." if show_methodology_captions else "")
    smr, _, _, tech_table, _, _, _, _, _ = build_configs()
    contingency_df = pd.DataFrame([
        calculate_contingency_kpis(st.session_state["cleaned_df"], SMRConfig(module_mw=smr.module_mw, modules=modules, min_output_fraction=smr.min_output_fraction, ramp_rate_fraction_per_hour=smr.ramp_rate_fraction_per_hour, allow_module_shutdown=smr.allow_module_shutdown), tech_table) | {"modules": modules}
        for modules in [2, 4, 6]
    ])
    display_dataframe(contingency_df, table_type="contingency")
    render_plot(plot_contingency_comparison(contingency_df), "For island systems, a smaller module size reduces the impact of a single reactor-unit trip compared with one large generation block." if show_methodology_captions else "")

    render_section_header("Fossil Fuel and CO2 Breakdown", "This section translates remaining fossil electricity generation into indicative fuel and CO2 estimates.")
    if st.session_state["fossil_by_technology"].get(highlight_key) is not None and not st.session_state["fossil_by_technology"][highlight_key].empty:
        render_plot(plot_fossil_by_technology(st.session_state["fossil_by_technology"][highlight_key], "dispatch_mwh"), "This chart shows which simplified fossil technologies still supply electricity under the highlighted scenario." if show_methodology_captions else "")
        render_plot(plot_fossil_by_technology(st.session_state["fossil_by_technology"][highlight_key], "co2_tonnes"), "This chart shows which technologies contribute most to the remaining indicative CO2 emissions." if show_methodology_captions else "")
    else:
        render_info_box("Fossil detail unavailable", "Technology-specific fossil breakdown is not available for the currently displayed scenario selection.")

    render_section_header("Scenario Ranking and Interpretation", "No single scenario is automatically best in every respect. This section helps identify trade-offs.")
    best = identify_best_scenarios(filtered_summary)
    display_dataframe(
        pd.DataFrame(
            {
                "Ranking Area": ["Best for fossil reduction", "Best for curtailment reduction", "Best for CO2 reduction", "Best for RES utilisation", "Best balanced score"],
                "Scenario": [best.get("fossil_reduction"), best.get("curtailment"), best.get("co2"), best.get("res_utilisation"), best.get("overall_balance")],
            }
        ),
        table_type="ranking",
    )
    if st.session_state["score_df"] is not None and not st.session_state["score_df"].empty:
        score_df = st.session_state["score_df"]
        if "scenario_key" in score_df.columns:
            score_df = score_df[score_df["scenario_key"].isin(display_keys)]
        render_plot(plot_scenario_scores(score_df), "The weighted score is a decision-support tool rather than an absolute measure of feasibility." if show_methodology_captions else "")
        display_dataframe(score_df, table_type="scores")

    render_section_header("Warnings and Limitations", "Important interpretation notes for thesis use.")
    with st.expander("Important Interpretation Notes", expanded=False):
        for warning in check_result_consistency(filtered_summary):
            render_warning_box("Consistency warning", warning)
        for caution in generate_cautions(filtered_summary):
            st.write(f"- {caution}")
        st.write("- Official curtailment and simulated curtailment are not identical concepts.")
        st.write("- Fuel and CO2 calculations are indicative.")
        st.write("- No power-flow, frequency stability, market, or licensing analysis is performed.")
        st.write("- Installed capacity is used for capacity factor, not direct curtailment calculation.")


def render_export_and_report() -> None:
    render_page_title("Export and Report", "Export cleaned data, scenario outputs, figures and a thesis-ready report.")
    if st.session_state["cleaned_df"] is None:
        st.info("Load the annual dataset first.")
        return
    if st.button("Generate exports", type="primary"):
        run_dir = create_timestamped_output_folder()
        save_dataframe_csv(st.session_state["cleaned_df"], run_dir / "cyprus_operational_2025_clean.csv")
        if st.session_state["summary_df"] is not None:
            export_scenario_results(st.session_state["scenario_results"], st.session_state["summary_df"])
        balance_export = pd.DataFrame([st.session_state["balance_validation_summary"]]) if st.session_state["balance_validation_summary"] else pd.DataFrame()
        baseline_export = pd.DataFrame([calculate_baseline_kpis(st.session_state["cleaned_df"])])
        ramp_export = pd.DataFrame([v | {"scenario": k} for k, v in st.session_state["ramping_results"].items()]) if st.session_state["ramping_results"] else pd.DataFrame()
        reserve_export = pd.DataFrame([v | {"scenario": k} for k, v in st.session_state["reserve_results"].items()]) if st.session_state["reserve_results"] else pd.DataFrame()
        grid_support_export = pd.DataFrame([v | {"scenario": k} for k, v in st.session_state.get("grid_support_results", {}).items()]) if st.session_state.get("grid_support_results") else pd.DataFrame()
        smr, _, _, tech_table, _, _, _, _, _ = build_configs()
        contingency_export = pd.DataFrame([calculate_contingency_kpis(st.session_state["cleaned_df"], SMRConfig(module_mw=smr.module_mw, modules=modules, min_output_fraction=smr.min_output_fraction, ramp_rate_fraction_per_hour=smr.ramp_rate_fraction_per_hour, allow_module_shutdown=smr.allow_module_shutdown), tech_table) | {"modules": modules} for modules in [2, 4, 6]])
        utilisation_export = st.session_state["summary_df"][["scenario", "smr_utilisation_percent", "smr_full_load_hours", "smr_average_output_mw", "smr_time_at_minimum_percent", "smr_time_at_maximum_percent"]] if st.session_state["summary_df"] is not None else pd.DataFrame()
        flexible_export = st.session_state["summary_df"][["scenario", "total_flexible_demand_mwh", "desalinated_water_m3", "hydrogen_kg"]] if st.session_state["summary_df"] is not None else pd.DataFrame()
        cost_cols = [col for col in ["scenario", "estimated_fuel_cost_eur", "estimated_carbon_cost_eur", "indicative_total_operational_saving_vs_S1_eur"] if st.session_state["summary_df"] is not None and col in st.session_state["summary_df"].columns]
        cost_export = st.session_state["summary_df"][cost_cols] if cost_cols else pd.DataFrame()
        curtailment_summary_export = pd.DataFrame([st.session_state["curtailment_summary"]]) if st.session_state["curtailment_summary"] else pd.DataFrame()
        monthly_curtailment_export = st.session_state["curtailment_monthly_df"] if st.session_state["curtailment_monthly_df"] is not None else pd.DataFrame()
        res_capacity_export = capacity_assumptions_to_dataframe(st.session_state["res_capacity_assumptions"]) if st.session_state.get("res_capacity_assumptions") is not None else pd.DataFrame()
        capacity_factor_export = pd.DataFrame([st.session_state["capacity_factor_summary"]]) if st.session_state.get("capacity_factor_summary") else pd.DataFrame()
        res_curtailment_context_export = pd.DataFrame([st.session_state["official_pv_validation_summary"]]) if st.session_state.get("official_pv_validation_summary") else pd.DataFrame()
        scenario_definitions_export = st.session_state["summary_df"].attrs.get("scenario_definitions_df", pd.DataFrame()) if st.session_state["summary_df"] is not None else pd.DataFrame()
        assumptions_used_export = st.session_state["summary_df"].attrs.get("assumptions_used_df", pd.DataFrame()) if st.session_state["summary_df"] is not None else pd.DataFrame()
        core_thesis_export = pd.DataFrame([{"Scenario": get_preset(key)["display_name"], "Purpose": get_preset(key)["purpose"]} for key in CORE_THESIS_SCENARIOS])
        category_descriptions_export = pd.DataFrame([{"Scenario Category": value["display_name"], "Description": value["description"]} for value in SCENARIO_CATEGORIES.values()])
        methodology_notes_export = pd.DataFrame({"Methodology Note": [
            "Predefined scenarios are locked to keep thesis results reproducible.",
            "Custom scenarios are exploratory and should be documented carefully if used in formal reporting.",
            "Each scenario export stores the assumptions used at runtime.",
        ]})
        export_human_readable_workbook(
            st.session_state["validation"],
            st.session_state["assumptions"],
            st.session_state["summary_df"],
            st.session_state["sensitivity_df"],
            balance_validation_df=balance_export,
            baseline_kpis_df=baseline_export,
            fossil_by_technology=st.session_state["fossil_by_technology"],
             ramping_df=ramp_export,
             reserve_df=reserve_export,
             grid_support_df=grid_support_export,
             contingency_df=contingency_export,
            utilisation_df=utilisation_export,
            flexible_df=flexible_export,
            cost_df=cost_export,
            score_df=st.session_state["score_df"],
            curtailment_summary_df=curtailment_summary_export,
            monthly_curtailment_df=monthly_curtailment_export,
            official_comparison_df=st.session_state["official_vs_simulated_curtailment_df"],
            res_capacity_df=res_capacity_export,
            capacity_factor_df=capacity_factor_export,
            res_curtailment_context_df=res_curtailment_context_export,
            scenario_definitions_df=scenario_definitions_export,
            assumptions_used_df=assumptions_used_export,
            core_thesis_df=core_thesis_export,
            category_descriptions_df=category_descriptions_export,
            methodology_notes_df=methodology_notes_export,
        )
        generate_markdown_report(
            st.session_state["validation"],
            st.session_state["assumptions"],
            st.session_state["summary_df"],
            DEFAULT_REPORT_PATH,
            official_curtailment_summary=st.session_state["curtailment_summary"],
            official_pv_validation=st.session_state["official_pv_validation_summary"],
            monthly_curtailment_df=st.session_state["curtailment_monthly_df"],
            official_vs_simulated_df=st.session_state["official_vs_simulated_curtailment_df"],
            capacity_factor_summary=st.session_state["capacity_factor_summary"],
            res_capacity_df=res_capacity_export,
        )
        if st.session_state["summary_df"] is not None:
            save_dataframe_csv(st.session_state["summary_df"], run_dir / "dashboard_summary.csv")
        render_success_box("Exports generated", f"Exports were written to {run_dir}")
    if DEFAULT_REPORT_PATH.exists():
        st.download_button("Download markdown report", DEFAULT_REPORT_PATH.read_text(encoding="utf-8"), file_name=DEFAULT_REPORT_PATH.name)
    workbook = Path("outputs/reports/cysmr_flex_human_readable_results.xlsx")
    if workbook.exists():
        st.download_button("Download human-readable workbook", workbook.read_bytes(), file_name=workbook.name)
    for fig in export_all_figures():
        st.write(str(fig))


def render_methodology() -> None:
    render_page_title("Methodology Notes", "This page summarises the modelling approach, key equations, assumptions and limitations in thesis-ready language.")
    sections = {
        "Dataset validation": "The model checks the annual Cyprus dataset for time resolution, missing timestamps, unrealistic values, and internal balance between demand, renewables and conventional generation.",
        "Cyprus baseline characterisation": "The baseline analysis uses measured 2025 data to describe electricity demand, renewable generation, conventional generation, residual demand, seasonal patterns, and evening ramps.",
        "Installed capacity, accepted generation and curtailment": "Installed RES capacity represents the nominal connected capacity of renewable generation assets. It is used to calculate capacity factors and to check the plausibility of annual production. It is not used directly to calculate curtailment, because actual PV and wind generation depend on irradiance, wind resource, weather, plant availability and losses.",
        "SMR availability modelling": "Optional availability assumptions can reduce SMR capacity through an annual availability factor or a simplified staggered outage schedule.",
        "Ramping analysis": "Ramping indicators measure how fast residual demand, fossil generation and SMR output change over time.",
        "Reserve margin": "Reserve margin is treated as a simplified adequacy indicator rather than a formal reliability study.",
        "N-1 contingency indicator": "The contingency indicator estimates the effect of losing one large generating unit, which is important for island systems.",
        "Fossil fuel and emissions": "Remaining fossil generation is converted into estimated fuel use and CO2 emissions using simplified efficiency and emission assumptions.",
        "Flexible demand extension": "Optional flexible demand can absorb surplus electricity before curtailment and can represent desalination, hydrogen electrolysis, or a generic flexible load.",
        "Sensitivity analysis": "Sensitivity analysis tests whether results change when assumptions about SMR size, flexibility, PV level, storage, and availability are varied.",
        "Weighted scenario scoring": "The scoring model combines selected KPIs into an adjustable decision-support score. It is not an absolute feasibility metric.",
        "Official curtailment validation method": "PV curtailment is not estimated by subtracting actual PV production from installed PV capacity. Instead, accepted PV generation is taken from the 2025 production dataset and officially curtailed PV energy is taken from the daily curtailment reports. Estimated available PV energy is the sum of accepted and curtailed PV energy.",
        "Scenario framework and assumption control": "The model uses predefined scenario presets to ensure that scenario results are reproducible. Each preset has a fixed set of assumptions, including SMR size, operating mode, PV multiplier, battery configuration and flexibility options. A custom scenario mode is also provided for exploratory analysis, where assumptions can be manually modified. All scenario outputs store the assumptions used at runtime to preserve traceability.",
        "Limitations": "The model does not perform transient stability analysis, detailed unit commitment, nuclear licensing assessment, or full market modelling.",
    }
    for title, text in sections.items():
        render_section_header(title)
        st.write(text)
    display_dataframe(
        pd.DataFrame(
            [
                {
                    "Scenario Category": value["display_name"],
                    "Purpose": value["description"],
                    "Scenarios": ", ".join(get_preset(scenario_key)["id"] for scenario_key in value["scenario_keys"]),
                }
                for value in SCENARIO_CATEGORIES.values()
            ]
        ),
        table_type="scenario_categories",
    )
    render_explanation_panel(
        "Official Curtailment Validation Method",
        CURTAILMENT_METHOD_NOTE,
        technical_text="E_PV,actual = Σ P_PV(t) Δt; E_PV,available = E_PV,actual + E_PV,curtailed; Curtailment Rate = E_PV,curtailed / E_PV,available × 100",
    )


def render_methodology_notes_page() -> None:
    render_page_title("Methodology Notes", "This page summarises the modelling approach, key equations, assumptions and limitations in thesis-ready language.")
    sections = {
        "Dataset validation": "The model checks the annual Cyprus dataset for time resolution, missing timestamps, unrealistic values, and internal balance between demand, renewables and conventional generation.",
        "Cyprus baseline characterisation": "The baseline analysis uses measured 2025 data to describe electricity demand, renewable generation, conventional generation, residual demand, seasonal patterns, evening ramps, and official curtailment context.",
        "Installed capacity, accepted generation and curtailment": "Installed RES capacity represents the nominal connected capacity of renewable generation assets. It is used to calculate capacity factors and to check the plausibility of annual production. It is not used directly to calculate curtailment, because actual PV and wind generation depend on irradiance, wind resource, weather, plant availability and losses.",
        "SMR availability modelling": "Optional availability assumptions can reduce SMR capacity through an annual availability factor or a simplified staggered outage schedule.",
        "Ramping analysis": "Ramping indicators measure how fast residual demand, fossil generation and SMR output change over time.",
        "Reserve margin": "Reserve margin is treated as a simplified adequacy indicator rather than a formal reliability study.",
        "N-1 contingency indicator": "The contingency indicator estimates the effect of losing one large generating unit, which is important for island systems.",
        "Fossil fuel and emissions": "Remaining fossil generation is converted into estimated fuel use and CO2 emissions using simplified efficiency and emission assumptions.",
        "Flexible demand extension": "Optional flexible demand can absorb surplus electricity before curtailment and can represent desalination, hydrogen electrolysis, or a generic flexible load.",
        "Sensitivity analysis": "Sensitivity analysis tests whether results change when assumptions about SMR size, flexibility, PV level, storage, and availability are varied.",
        "Weighted scenario scoring": "The scoring model combines selected KPIs into an adjustable decision-support score. It is not an absolute feasibility metric.",
        "Official curtailment validation method": "Curtailment is not estimated by subtracting accepted PV production from installed PV capacity. Accepted PV generation is taken from the 2025 production dataset, while officially curtailed RES/PV energy is taken from the daily curtailment reports. Estimated available PV generation is the sum of accepted PV generation and officially curtailed RES/PV energy.",
        "Scenario framework and assumption control": "The model uses predefined scenario presets to ensure that scenario results are reproducible. Each preset has a fixed set of assumptions, including SMR size, operating mode, PV multiplier, battery configuration and flexibility options. A custom scenario mode is also provided for exploratory analysis, where assumptions can be manually modified. All scenario outputs store the assumptions used at runtime to preserve traceability.",
        "Limitations": "The model does not perform transient stability analysis, detailed unit commitment, nuclear licensing assessment, or full market modelling.",
    }
    for title, text in sections.items():
        render_section_header(title)
        st.write(text)
    display_dataframe(
        pd.DataFrame(
            [
                {
                    "Scenario Category": value["display_name"],
                    "Purpose": value["description"],
                    "Scenarios": ", ".join(get_preset(scenario_key)["id"] for scenario_key in value["scenario_keys"]),
                }
                for value in SCENARIO_CATEGORIES.values()
            ]
        ),
        table_type="scenario_categories",
    )
    render_explanation_panel(
        "Official Curtailment Validation Method",
        CURTAILMENT_METHOD_NOTE,
        technical_text="E_PV,accepted = sum(P_PV(t) * dt); E_PV,available = E_PV,accepted + E_RES/PV,curtailed; Curtailment Rate = E_RES/PV,curtailed / E_PV,available x 100",
    )
    render_explanation_panel(
        "Installed RES Capacity and Capacity Factors",
        "The annual production dataset is interpreted as accepted generation after system restrictions. The official curtailment report provides estimated curtailed RES/PV energy. Estimated available PV generation is therefore calculated by adding accepted PV generation and official curtailed RES/PV energy.",
        technical_text="Accepted PV Capacity Factor = E_PV,accepted / (P_PV,installed * 8760) * 100; Available PV Capacity Factor = E_PV,available / (P_PV,installed * 8760) * 100",
    )


def main() -> None:
    startup_checks()
    inject_global_styles()
    initialise_state()
    maybe_load_existing_dataset()
    page = st.sidebar.radio("Navigation", ["Home", "Data Import and Validation", "Cyprus Baseline Analysis", "Model Assumptions", "Scenario Simulation", "Sensitivity Analysis", "Results Dashboard", "Export and Report", "Methodology Notes"])
    pages = {
        "Home": render_home,
        "Data Import and Validation": render_data_import,
        "Cyprus Baseline Analysis": render_baseline_analysis,
        "Model Assumptions": render_model_assumptions,
        "Scenario Simulation": render_scenario_simulation,
        "Sensitivity Analysis": render_sensitivity_analysis,
        "Results Dashboard": render_results_dashboard,
        "Export and Report": render_export_and_report,
        "Methodology Notes": render_methodology_notes_page,
    }
    pages[page]()


if __name__ == "__main__":
    main()

"""CySMR-Flex Streamlit application."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import streamlit as st

from src.annual_generation_parser import list_annual_candidates, parse_annual_generation_file, parse_primary_annual_file_from_raw, save_clean_annual_dataset
from src.availability_model import AvailabilityConfig
from src.baseline_analysis import add_residual_load, baseline_comparison, calculate_baseline_kpis, daily_statistics, evening_ramp_series, monthly_summary
from src.battery_model import BatteryConfig
from src.config import DEFAULT_ASSUMPTIONS_PATH, DEFAULT_REPORT_PATH, FOSSIL_ASSUMPTIONS_PATH, FIGURES_DIR, PRIMARY_CLEAN_DATASET_PATH, detect_primary_annual_file, ensure_project_directories, load_default_assumptions
from src.contingency_analysis import calculate_contingency_kpis
from src.cost_model import CostConfig
from src.data_validation import detect_time_resolution, validation_summary
from src.dispatch_engine import run_all_scenarios
from src.export_utils import create_timestamped_output_folder, export_all_figures, export_human_readable_workbook, export_scenario_results, save_dataframe_csv, save_excel_workbook, save_json
from src.flexible_demand import FlexibleDemandConfig
from src.logging_utils import setup_logger
from src.plotting import (
    plot_average_daily_profile,
    plot_battery_soc,
    plot_contingency_comparison,
    plot_dispatch_period,
    plot_duration_curve,
    plot_evening_ramp_distribution,
    plot_flexible_demand_utilisation,
    plot_fossil_by_technology,
    plot_kpi_bar,
    plot_monthly_energy,
    plot_ramp_duration_curve,
    plot_reserve_margin,
    plot_scenario_scores,
    plot_sensitivity_scatter_or_heatmap,
    plot_smr_availability,
    plot_smr_output_duration_curve,
    plot_system_balance_validation,
    plot_time_series,
)
from src.ramping_analysis import calculate_evening_ramps, calculate_ramps
from src.report_generator import generate_markdown_report
from src.result_interpreter import check_result_consistency, generate_cautions, generate_plain_language_findings, identify_best_scenarios, interpret_scenario_summary
from src.scenario_manager import apply_multipliers, run_sensitivity_grid
from src.scoring_model import ScoreWeights
from src.smr_model import SMRConfig
from src.system_validation import validate_system_balance
from src.tsoc_export_parser import merge_secondary_exports, parse_curtailment_file, parse_secondary_export_file, save_secondary_export_dataset
from src.ui_components import render_explanation_panel, render_info_box, render_kpi_card, render_page_title, render_section_header, render_success_box, render_warning_box
from src.ui_labels import SCENARIO_EXPLANATIONS, TERM_HELP, format_table_for_display
from src.ui_style import inject_global_styles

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
        "balance_validation_df": None,
        "balance_validation_summary": None,
        "scenario_results": {},
        "summary_df": None,
        "score_df": None,
        "sensitivity_df": None,
        "fossil_by_technology": {},
        "fossil_by_station": {},
        "reserve_results": {},
        "ramping_results": {},
        "assumptions": load_default_assumptions(),
        "fossil_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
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


def _update_balance_validation(df: pd.DataFrame) -> None:
    dt_hours = detect_time_resolution(df).dt_hours
    balance_df, balance_summary = validate_system_balance(add_residual_load(df), dt_hours)
    st.session_state["balance_validation_df"] = balance_df
    st.session_state["balance_validation_summary"] = balance_summary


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
    render_warning_box("Important note", "The model is an operational energy-balance simulation. It does not perform nuclear safety analysis, licensing assessment, full market modelling, or transient grid stability analysis.")


def render_data_import() -> None:
    render_page_title("Data Import and Validation", "Load the Cyprus electricity data and check whether it is complete, consistent and suitable for simulation.")
    render_info_box("Required main file", "The preferred input is the full-year 2025 Cyprus electricity system file. This gives 15-minute values for demand, PV, wind and conventional generation.")
    render_info_box("Why validation matters", "Before running scenarios, the dataset must be checked for missing timestamps, duplicates, unrealistic values and correct time resolution.")
    render_info_box("Optional Curtailment Data", "If you have curtailment data, upload it here for validation only. Measured curtailment is used for validation only, not as a replacement for scenario output.")
    annual_candidates = list_annual_candidates(Path("data_raw"))
    detected_default = detect_primary_annual_file(Path("data_raw"))
    candidate_names = ["<None>"] + [path.name for path in annual_candidates]
    default_index = candidate_names.index(detected_default.name) if detected_default and detected_default.name in candidate_names else 0
    selected_candidate = st.selectbox("Annual system generation file from data_raw", candidate_names, index=default_index)
    annual_upload = st.file_uploader("Upload annual 2025 generation file", type=["xls", "xlsx"])
    secondary_uploads = st.file_uploader("Optional secondary validation files", type=["xls", "xlsx"], accept_multiple_files=True)
    curtailment_upload = st.file_uploader("Optional curtailment validation file", type=["xls", "xlsx"], accept_multiple_files=False)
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
        frame, meta = parse_curtailment_file(io.BytesIO(curtailment_upload.read()), filename=curtailment_upload.name)
        st.session_state["curtailment_df"] = frame
        st.session_state["curtailment_meta"] = meta
        render_success_box("Curtailment file loaded", f"Detected curtailment columns: {', '.join(meta['detected_columns'])}")
    if st.session_state["cleaned_df"] is not None:
        summary = st.session_state["validation"]
        cols = st.columns(4)
        kpis = [
            ("Date range", f"{summary['date_range_start'].date()} to {summary['date_range_end'].date()}"),
            ("Number of records", f"{summary['number_of_rows']:,}"),
            ("Detected timestep", str(summary["time_resolution_detected"])),
            ("Validation confidence", "High" if summary["number_of_rows"] >= 35000 else "Review"),
        ]
        for col, (label, value) in zip(cols, kpis):
            with col:
                render_kpi_card(label, value)
        st.dataframe(format_table_for_display(st.session_state["cleaned_df"].head(20)), use_container_width=True)
        st.dataframe(format_table_for_display(st.session_state["validation_df"]), use_container_width=True)
        if st.session_state["balance_validation_summary"] is not None:
            b = st.session_state["balance_validation_summary"]
            render_section_header("System Balance Validation", "This checks whether measured conventional generation approximately equals electricity demand minus PV and wind.")
            render_kpi_card("Validation status", b["validation_status"])
            render_kpi_card("Average balance difference", f"{b['mean_difference_mw']:,.1f}", "MW")
            render_kpi_card("Maximum absolute difference", f"{b['max_absolute_difference_mw']:,.1f}", "MW")
            render_explanation_panel("What this validation means", b["explanation"])
            render_plot(plot_system_balance_validation(st.session_state["balance_validation_df"].iloc[: 7 * 96]), "This view compares measured conventional generation against the residual demand that remains after PV and wind generation are subtracted.")


def render_baseline_analysis() -> None:
    render_page_title("Cyprus Baseline Analysis", "This page describes the real Cyprus electricity system before any SMR scenario is applied.")
    df = st.session_state["cleaned_df"]
    if df is None:
        st.info("Load and validate the annual dataset first.")
        return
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
    st.dataframe(format_table_for_display(monthly_summary(df)), use_container_width=True)
    st.dataframe(format_table_for_display(daily_statistics(df).head(31)), use_container_width=True)


def render_model_assumptions() -> None:
    render_page_title("Model Assumptions", "This page defines the main assumptions used by the simulation. These assumptions can be changed to test different technical conditions.")
    a = st.session_state["assumptions"]
    tabs = st.tabs(["SMR", "Battery", "Fossil Fleet", "Reserve / Reliability", "Flexible Demand", "Cost Context", "Scoring Weights"])
    with tabs[0]:
        render_info_box("SMR Reference Design", "The model uses a NuScale-type SMR as the reference because it is a real publicly documented modular light-water SMR design.")
        a["smr"]["module_mw"] = st.number_input("Module capacity (MWe)", value=float(a["smr"]["module_mw"]), min_value=1.0, help=TERM_HELP["SMR"])
        a["smr"]["default_modules"] = st.number_input("Number of modules", value=int(a["smr"]["default_modules"]), min_value=1, max_value=6)
        a["smr"]["min_output_fraction"] = st.slider("Minimum stable output", 0.0, 1.0, float(a["smr"]["min_output_fraction"]), 0.05, help=TERM_HELP["Minimum stable output"])
        a["smr"]["ramp_rate_fraction_per_hour"] = st.slider("Ramp rate fraction per hour", 0.01, 1.0, float(a["smr"]["ramp_rate_fraction_per_hour"]), 0.01, help=TERM_HELP["Ramp rate"])
        a["smr"]["allow_module_shutdown"] = st.checkbox("Allow module shutdown", value=bool(a["smr"]["allow_module_shutdown"]))
        a["smr"]["availability_mode"] = st.selectbox("SMR availability mode", ["none", "factor", "staggered"], index=["none", "factor", "staggered"].index(a["smr"].get("availability_mode", "none")))
        a["smr"]["availability_factor"] = st.number_input("Annual availability factor", value=float(a["smr"].get("availability_factor", 0.95)), min_value=0.0, max_value=1.0)
        a["smr"]["outage_days_per_module"] = st.number_input("Outage days per module", value=int(a["smr"].get("outage_days_per_module", 18)), min_value=0, max_value=365)
        a["smr"]["stagger_outages"] = st.checkbox("Stagger outages", value=bool(a["smr"].get("stagger_outages", True)))
    with tabs[1]:
        a["battery"]["power_mw"] = st.number_input("Battery power (MW)", value=float(a["battery"]["power_mw"]), min_value=0.0)
        a["battery"]["energy_mwh"] = st.number_input("Battery energy (MWh)", value=float(a["battery"]["energy_mwh"]), min_value=0.0)
        a["battery"]["round_trip_efficiency"] = st.number_input("Battery round-trip efficiency", value=float(a["battery"]["round_trip_efficiency"]), min_value=0.01, max_value=1.0)
        a["battery"]["initial_soc_fraction"] = st.number_input("Initial state of charge", value=float(a["battery"]["initial_soc_fraction"]), min_value=0.0, max_value=1.0)
        a["battery"]["min_soc_fraction"] = st.number_input("Minimum state of charge", value=float(a["battery"]["min_soc_fraction"]), min_value=0.0, max_value=1.0)
        a["battery"]["max_soc_fraction"] = st.number_input("Maximum state of charge", value=float(a["battery"]["max_soc_fraction"]), min_value=0.0, max_value=1.0)
    with tabs[2]:
        a["fossil"]["mode"] = st.selectbox("Fossil modelling mode", ["average", "technology-specific", "cyprus-fleet"], index=["average", "technology-specific", "cyprus-fleet"].index(a["fossil"].get("mode", "average")))
        a["fossil"]["average_efficiency"] = st.number_input("Average fossil efficiency", value=float(a["fossil"]["average_efficiency"]), min_value=0.05, max_value=1.0)
        a["fossil"]["emission_factor_kgco2_per_mwh_fuel"] = st.number_input("Average emission factor (kgCO2/MWh fuel)", value=float(a["fossil"]["emission_factor_kgco2_per_mwh_fuel"]), min_value=0.0)
        st.session_state["fossil_table"] = st.data_editor(st.session_state["fossil_table"], use_container_width=True, num_rows="dynamic")
        render_warning_box("Fossil dispatch warning", "Technology-specific fossil dispatch is a simplified merit-order approximation and not a full unit commitment model.")
    with tabs[3]:
        a["reserve"]["include_battery"] = st.checkbox("Include battery in reserve margin", value=bool(a["reserve"]["include_battery"]))
        a["reserve"]["include_res"] = st.checkbox("Include PV and wind in reserve margin", value=bool(a["reserve"]["include_res"]))
        a["reserve"]["include_smr"] = st.checkbox("Include SMR in reserve margin", value=bool(a["reserve"]["include_smr"]))
        a["reserve"]["conventional_available_mw"] = st.number_input("Conventional available capacity override (MW, optional)", value=float(a["reserve"].get("conventional_available_mw", 0)), min_value=0.0)
        render_info_box("Reserve margin", TERM_HELP["Reserve margin"])
        render_info_box("Contingency", TERM_HELP["Contingency"])
    with tabs[4]:
        a["flexible_demand"]["enabled"] = st.checkbox("Enable flexible demand", value=bool(a["flexible_demand"]["enabled"]))
        a["flexible_demand"]["demand_type"] = st.selectbox("Flexible demand type", ["generic", "desalination", "hydrogen"], index=["generic", "desalination", "hydrogen"].index(a["flexible_demand"]["demand_type"]))
        a["flexible_demand"]["capacity_mw"] = st.number_input("Flexible demand capacity (MW)", value=float(a["flexible_demand"]["capacity_mw"]), min_value=0.0)
        a["flexible_demand"]["minimum_operating_power_mw"] = st.number_input("Minimum operating power (MW)", value=float(a["flexible_demand"]["minimum_operating_power_mw"]), min_value=0.0)
        a["flexible_demand"]["priority"] = st.selectbox("Flexible demand priority", ["before_battery", "after_battery"], index=["before_battery", "after_battery"].index(a["flexible_demand"]["priority"]))
        a["flexible_demand"]["desalination_kwh_per_m3"] = st.number_input("Desalination kWh per m3", value=float(a["flexible_demand"]["desalination_kwh_per_m3"]), min_value=0.1)
        a["flexible_demand"]["electrolysis_kwh_per_kg_h2"] = st.number_input("Electrolysis kWh per kg H2", value=float(a["flexible_demand"]["electrolysis_kwh_per_kg_h2"]), min_value=0.1)
        render_warning_box("Flexible demand warning", "This is an optional energy-use extension and does not model water network constraints, hydrogen storage, or economic feasibility.")
    with tabs[5]:
        a["cost"]["enabled"] = st.checkbox("Enable cost context", value=bool(a["cost"]["enabled"]))
        a["cost"]["fuel_cost_eur_per_tonne_hfo"] = st.number_input("Fuel cost EUR per tonne HFO", value=float(a["cost"]["fuel_cost_eur_per_tonne_hfo"]), min_value=0.0)
        a["cost"]["fuel_cost_eur_per_tonne_diesel"] = st.number_input("Fuel cost EUR per tonne diesel", value=float(a["cost"]["fuel_cost_eur_per_tonne_diesel"]), min_value=0.0)
        a["cost"]["fuel_cost_eur_per_mwh_gas_fuel"] = st.number_input("Fuel cost EUR per MWh gas fuel", value=float(a["cost"]["fuel_cost_eur_per_mwh_gas_fuel"]), min_value=0.0)
        a["cost"]["carbon_price_eur_per_tco2"] = st.number_input("Carbon price EUR per tonne CO2", value=float(a["cost"]["carbon_price_eur_per_tco2"]), min_value=0.0)
        a["cost"]["value_of_curtailment_eur_per_mwh"] = st.number_input("Value of curtailment EUR per MWh", value=float(a["cost"]["value_of_curtailment_eur_per_mwh"]), min_value=0.0)
        render_warning_box("Indicative cost warning", "Indicative only - not a full techno-economic assessment.")
    with tabs[6]:
        for key, label in [
            ("fossil_generation_reduction", "Fossil generation reduction weight"),
            ("co2_reduction", "CO2 reduction weight"),
            ("curtailment_reduction", "Curtailment reduction weight"),
            ("peak_fossil_reduction", "Peak fossil reduction weight"),
            ("smr_utilisation_quality", "SMR utilisation quality weight"),
        ]:
            a["scoring"][key] = st.number_input(label, value=float(a["scoring"][key]), min_value=0.0, max_value=1.0)
        render_info_box("Scoring model", "The score is a decision-support tool based on user-selected priorities. It is not an absolute measure of feasibility.")
    if st.button("Save assumptions"):
        save_json(a, DEFAULT_ASSUMPTIONS_PATH)
        st.session_state["fossil_table"].to_csv(FOSSIL_ASSUMPTIONS_PATH, index=False)
        render_success_box("Assumptions saved", "The updated model assumptions were written to disk.")


def render_scenario_simulation() -> None:
    render_page_title("Scenario Simulation", "Run the SMR, battery, and flexible-demand scenarios and compare how they affect the Cyprus system.")
    if st.session_state["cleaned_df"] is None:
        st.info("Load and validate the annual dataset first.")
        return
    st.dataframe(pd.DataFrame({"Scenario": list(SCENARIO_EXPLANATIONS.keys()), "Meaning": list(SCENARIO_EXPLANATIONS.values())}), use_container_width=True)
    selected = st.multiselect("Scenarios to run", ["S1", "S2", "S3", "S4", "S6", "S7", "S8"], default=["S1", "S2", "S3", "S4", "S6"])
    timestep_mode = st.radio("Simulation resolution", ["original 15-min", "hourly resample"], horizontal=True)
    pv_case = st.selectbox("PV case", list(PV_CASES.keys()))
    pv_multiplier = PV_CASES[pv_case] if PV_CASES[pv_case] is not None else st.number_input("Custom PV multiplier", value=1.0, min_value=0.0, step=0.05)
    load_multiplier = st.number_input("Electricity demand multiplier", value=1.0, min_value=0.0, step=0.05)
    wind_multiplier = st.number_input("Wind multiplier", value=1.0, min_value=0.0, step=0.05)
    if pv_multiplier != 1.0:
        render_warning_box("Future PV case", "This is a simulated future PV penetration case. It is not measured historical operation.")
    if st.button("Run simulation", type="primary"):
        df = apply_multipliers(st.session_state["cleaned_df"], load_multiplier, pv_multiplier, wind_multiplier)
        if timestep_mode == "hourly resample":
            df = resample_hourly(df)
        if st.session_state["curtailment_df"] is not None and "total_curtailment_mwh" in st.session_state["curtailment_df"].columns:
            df["measured_curtailment_mwh"] = st.session_state["curtailment_df"]["total_curtailment_mwh"].reindex(df.index, fill_value=0).to_numpy()
        smr, battery, fossil_assumptions, tech_table, availability, flexible, reserve, cost, scoring = build_configs()
        run = run_all_scenarios(
            df,
            selected,
            smr,
            battery,
            fossil_assumptions["mode"],
            fossil_assumptions,
            tech_table,
            availability_config=availability,
            flexible_config=flexible,
            reserve_options=reserve,
            cost_config=cost,
            score_weights=scoring,
        )
        st.session_state["scenario_results"] = run["results"]
        st.session_state["summary_df"] = run["summary_df"]
        st.session_state["score_df"] = run["score_df"]
        st.session_state["fossil_by_technology"] = run["fossil_by_technology"]
        st.session_state["fossil_by_station"] = run["fossil_by_station"]
        st.session_state["reserve_results"] = run["reserve_results"]
        st.session_state["ramping_results"] = run["ramping_results"]
        render_success_box("Simulation complete", "Scenario results were calculated successfully.")
    if st.session_state["summary_df"] is not None:
        render_explanation_panel("How to read this table", "Lower fossil generation means less electricity supplied by fossil plants. Lower curtailment means more renewable electricity is used instead of wasted.")
        st.dataframe(format_table_for_display(st.session_state["summary_df"]), use_container_width=True)
        chosen = st.selectbox("Scenario for dispatch plot", list(st.session_state["scenario_results"].keys()))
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
            "cost_config": cost,
            "score_weights": scoring,
        }
        st.session_state["sensitivity_df"] = run_sensitivity_grid(st.session_state["cleaned_df"], grid, fossil_assumptions["mode"], fossil_assumptions, tech_table)
        render_success_box("Sensitivity complete", "Sensitivity analysis results were generated.")
    if st.session_state["sensitivity_df"] is not None and not st.session_state["sensitivity_df"].empty:
        st.dataframe(format_table_for_display(st.session_state["sensitivity_df"]), use_container_width=True)
        render_plot(plot_sensitivity_scatter_or_heatmap(st.session_state["sensitivity_df"]), "This chart shows how changing SMR size, battery size and PV case shifts fossil reduction outcomes.")


def render_results_dashboard() -> None:
    render_page_title("Results Dashboard", "Compare scenarios, read the main findings, and review the system-level indicators under the selected assumptions.")
    summary_df = st.session_state["summary_df"]
    if summary_df is None or summary_df.empty:
        st.info("Run scenarios first.")
        return
    render_info_box("Main finding", interpret_scenario_summary(summary_df))
    for warning in check_result_consistency(summary_df):
        render_warning_box("Consistency warning", warning)
    for caution in generate_cautions(summary_df):
        st.caption(f"- {caution}")
    best = identify_best_scenarios(summary_df)
    cards = st.columns(6)
    best_row = summary_df.sort_values("total_fossil_mwh").iloc[0]
    metrics = [
        ("Fossil generation required", best_row["total_fossil_mwh"], "MWh"),
        ("Renewable curtailment", best_row["total_curtailment_mwh"], "MWh"),
        ("Estimated CO2 emissions", best_row["total_co2_tonnes"], "t"),
        ("SMR generation", best_row["total_smr_mwh"], "MWh"),
        ("RES utilisation", best_row["res_utilisation_percent"], "%"),
        ("Peak fossil requirement", best_row["peak_fossil_needed_mw"], "MW"),
    ]
    for col, (label, value, unit) in zip(cards, metrics):
        with col:
            render_kpi_card(label, f"{value:,.1f}" if unit in {"%", "MW"} else f"{value:,.0f}", unit)
    for metric in ["total_fossil_mwh", "total_curtailment_mwh", "total_co2_tonnes", "total_fuel_mass_tonnes"]:
        render_plot(plot_kpi_bar(summary_df, metric), "This comparison shows which operating strategy performs best on the selected annual indicator.")
    st.dataframe(pd.DataFrame({"Performance area": ["Best fossil reduction", "Best curtailment reduction", "Best CO2 reduction", "Best overall balance"], "Scenario": [best.get("fossil_reduction"), best.get("curtailment"), best.get("co2"), best.get("overall_balance")]}), use_container_width=True)
    chosen = st.selectbox("Scenario for detailed review", list(st.session_state["scenario_results"].keys()))
    result_df = st.session_state["scenario_results"][chosen]
    render_plot(plot_dispatch_period(result_df.iloc[: 7 * 96], "Dispatch Behaviour During Selected Period"), "This plot shows how the selected scenario balances electricity demand, renewables, SMR generation, battery action, flexible demand and fossil generation.")
    if "battery_soc_mwh" in result_df.columns and result_df["battery_soc_mwh"].sum() > 0:
        render_plot(plot_battery_soc(result_df.iloc[: 7 * 96]), "This plot shows how the battery fills and empties over the selected period.")
    if "available_smr_capacity_mw" in result_df.columns and result_df["available_smr_capacity_mw"].sum() > 0:
        render_plot(plot_smr_availability(result_df.iloc[: 14 * 96]), "This plot compares SMR output with the SMR capacity available after any outage assumptions are applied.")
        render_plot(plot_smr_output_duration_curve(result_df), "This duration curve shows how often the SMR operates at high or low output levels.")
    if st.session_state["fossil_by_technology"].get(chosen) is not None and not st.session_state["fossil_by_technology"][chosen].empty:
        render_plot(plot_fossil_by_technology(st.session_state["fossil_by_technology"][chosen], "dispatch_mwh"), "This chart shows how fossil generation is distributed across the simplified technology categories.")
        render_plot(plot_fossil_by_technology(st.session_state["fossil_by_technology"][chosen], "co2_tonnes"), "This chart shows how estimated CO2 emissions are distributed across technologies.")
    ramp_df = pd.DataFrame([st.session_state["ramping_results"][k] | {"scenario": k} for k in st.session_state["ramping_results"]]) if st.session_state["ramping_results"] else pd.DataFrame()
    if not ramp_df.empty:
        st.dataframe(format_table_for_display(ramp_df), use_container_width=True)
    reserve_df = pd.DataFrame([st.session_state["reserve_results"][k] | {"scenario": k} for k in st.session_state["reserve_results"]]) if st.session_state["reserve_results"] else pd.DataFrame()
    if not reserve_df.empty:
        st.dataframe(format_table_for_display(reserve_df), use_container_width=True)
        render_plot(plot_reserve_margin(result_df), "Reserve margin is a simplified adequacy indicator showing how much capacity remains above demand.")
    smr, _, _, tech_table, _, _, _, _, _ = build_configs()
    contingency_rows = []
    for modules in [2, 4, 6]:
        local_smr = SMRConfig(module_mw=smr.module_mw, modules=modules, min_output_fraction=smr.min_output_fraction, ramp_rate_fraction_per_hour=smr.ramp_rate_fraction_per_hour, allow_module_shutdown=smr.allow_module_shutdown)
        contingency_rows.append(calculate_contingency_kpis(st.session_state["cleaned_df"], local_smr, tech_table) | {"modules": modules})
    contingency_df = pd.DataFrame(contingency_rows)
    st.dataframe(format_table_for_display(contingency_df), use_container_width=True)
    render_plot(plot_contingency_comparison(contingency_df), "For island grids, unit size matters. A smaller modular unit can reduce the effect of a single generator trip compared with one large unit.")
    if "flexible_demand_mw" in result_df.columns and result_df["flexible_demand_mw"].sum() > 0:
        render_plot(plot_flexible_demand_utilisation(result_df.iloc[: 7 * 96]), "This plot shows when optional flexible demand absorbs surplus electricity that would otherwise be curtailed.")
    if st.session_state["score_df"] is not None and not st.session_state["score_df"].empty:
        render_plot(plot_scenario_scores(st.session_state["score_df"]), "The score is a decision-support tool based on the selected priorities. It is not an absolute measure of feasibility.")
        st.dataframe(format_table_for_display(st.session_state["score_df"]), use_container_width=True)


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
        smr, _, _, tech_table, _, _, _, _, _ = build_configs()
        contingency_export = pd.DataFrame([calculate_contingency_kpis(st.session_state["cleaned_df"], SMRConfig(module_mw=smr.module_mw, modules=modules, min_output_fraction=smr.min_output_fraction, ramp_rate_fraction_per_hour=smr.ramp_rate_fraction_per_hour, allow_module_shutdown=smr.allow_module_shutdown), tech_table) | {"modules": modules} for modules in [2, 4, 6]])
        utilisation_export = st.session_state["summary_df"][["scenario", "smr_utilisation_percent", "smr_full_load_hours", "smr_average_output_mw", "smr_time_at_minimum_percent", "smr_time_at_maximum_percent"]] if st.session_state["summary_df"] is not None else pd.DataFrame()
        flexible_export = st.session_state["summary_df"][["scenario", "total_flexible_demand_mwh", "desalinated_water_m3", "hydrogen_kg"]] if st.session_state["summary_df"] is not None else pd.DataFrame()
        cost_cols = [col for col in ["scenario", "estimated_fuel_cost_eur", "estimated_carbon_cost_eur", "indicative_total_operational_saving_vs_S1_eur"] if st.session_state["summary_df"] is not None and col in st.session_state["summary_df"].columns]
        cost_export = st.session_state["summary_df"][cost_cols] if cost_cols else pd.DataFrame()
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
            contingency_df=contingency_export,
            utilisation_df=utilisation_export,
            flexible_df=flexible_export,
            cost_df=cost_export,
            score_df=st.session_state["score_df"],
        )
        generate_markdown_report(st.session_state["validation"], st.session_state["assumptions"], st.session_state["summary_df"], DEFAULT_REPORT_PATH)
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
        "SMR availability modelling": "Optional availability assumptions can reduce SMR capacity through an annual availability factor or a simplified staggered outage schedule.",
        "Ramping analysis": "Ramping indicators measure how fast residual demand, fossil generation and SMR output change over time.",
        "Reserve margin": "Reserve margin is treated as a simplified adequacy indicator rather than a formal reliability study.",
        "N-1 contingency indicator": "The contingency indicator estimates the effect of losing one large generating unit, which is important for island systems.",
        "Fossil fuel and emissions": "Remaining fossil generation is converted into estimated fuel use and CO2 emissions using simplified efficiency and emission assumptions.",
        "Flexible demand extension": "Optional flexible demand can absorb surplus electricity before curtailment and can represent desalination, hydrogen electrolysis, or a generic flexible load.",
        "Sensitivity analysis": "Sensitivity analysis tests whether results change when assumptions about SMR size, flexibility, PV level, storage, and availability are varied.",
        "Weighted scenario scoring": "The scoring model combines selected KPIs into an adjustable decision-support score. It is not an absolute feasibility metric.",
        "Limitations": "The model does not perform transient stability analysis, detailed unit commitment, nuclear licensing assessment, or full market modelling.",
    }
    for title, text in sections.items():
        render_section_header(title)
        st.write(text)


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
        "Methodology Notes": render_methodology,
    }
    pages[page]()


if __name__ == "__main__":
    main()

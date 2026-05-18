"""CySMR-Flex Streamlit application with presentation-focused UI."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.annual_generation_parser import (
    list_annual_candidates,
    parse_annual_generation_file,
    parse_primary_annual_file_from_raw,
    save_clean_annual_dataset,
)
from src.baseline_analysis import (
    add_residual_load,
    baseline_comparison,
    calculate_baseline_kpis,
    daily_statistics,
    evening_ramp_series,
    monthly_summary,
)
from src.battery_model import BatteryConfig
from src.config import (
    DEFAULT_ASSUMPTIONS_PATH,
    DEFAULT_REPORT_PATH,
    FOSSIL_ASSUMPTIONS_PATH,
    FIGURES_DIR,
    OUTPUTS_DIR,
    PRIMARY_CLEAN_DATASET_PATH,
    detect_primary_annual_file,
    ensure_project_directories,
    load_default_assumptions,
)
from src.data_validation import detect_time_resolution, validation_summary
from src.dispatch_engine import run_all_scenarios
from src.export_utils import (
    create_timestamped_output_folder,
    export_all_figures,
    export_human_readable_workbook,
    export_scenario_results,
    save_dataframe_csv,
    save_excel_workbook,
    save_json,
)
from src.logging_utils import setup_logger
from src.plotting import (
    plot_average_daily_profile,
    plot_battery_soc,
    plot_dispatch_period,
    plot_duration_curve,
    plot_kpi_bar,
    plot_monthly_energy,
    plot_sensitivity_scatter_or_heatmap,
    plot_time_series,
)
from src.report_generator import generate_markdown_report
from src.result_interpreter import (
    check_result_consistency,
    generate_cautions,
    generate_plain_language_findings,
    identify_best_scenarios,
    interpret_scenario_summary,
)
from src.scenario_manager import apply_multipliers, run_sensitivity_grid
from src.smr_model import SMRConfig
from src.tsoc_export_parser import merge_secondary_exports, parse_secondary_export_file, save_secondary_export_dataset
from src.ui_components import (
    render_explanation_panel,
    render_info_box,
    render_kpi_card,
    render_page_title,
    render_section_header,
    render_success_box,
    render_warning_box,
)
from src.ui_labels import KPI_LABELS, SCENARIO_EXPLANATIONS, TERM_HELP, format_table_for_display, prettify_label
from src.ui_style import inject_global_styles

logger = setup_logger("cysmr_flex_app")

st.set_page_config(page_title="CySMR-Flex", layout="wide")

SOURCE_CAPTION = "Source: Model output based on Cyprus electricity system data and selected scenario assumptions."


def initialise_state() -> None:
    defaults = {
        "cleaned_df": None,
        "validation": None,
        "validation_df": None,
        "annual_metadata": None,
        "secondary_exports": None,
        "secondary_metadata": [],
        "scenario_results": {},
        "summary_df": None,
        "sensitivity_df": None,
        "assumptions": load_default_assumptions(),
        "fossil_table": pd.read_csv(FOSSIL_ASSUMPTIONS_PATH),
        "active_pv_multiplier": 1.0,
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


def startup_checks() -> None:
    """Create directories and keep startup tolerant when no data is present."""
    ensure_project_directories()


def build_configs() -> tuple[SMRConfig, BatteryConfig, dict[str, Any], pd.DataFrame]:
    assumptions = st.session_state["assumptions"]
    smr_config = SMRConfig(
        module_mw=float(assumptions["smr"]["module_mw"]),
        modules=int(assumptions["smr"]["default_modules"]),
        min_output_fraction=float(assumptions["smr"]["min_output_fraction"]),
        ramp_rate_fraction_per_hour=float(assumptions["smr"]["ramp_rate_fraction_per_hour"]),
        allow_module_shutdown=bool(assumptions["smr"]["allow_module_shutdown"]),
    )
    battery_config = BatteryConfig(
        power_mw=float(assumptions["battery"]["power_mw"]),
        energy_mwh=float(assumptions["battery"]["energy_mwh"]),
        round_trip_efficiency=float(assumptions["battery"]["round_trip_efficiency"]),
        initial_soc_fraction=float(assumptions["battery"]["initial_soc_fraction"]),
        min_soc_fraction=float(assumptions["battery"]["min_soc_fraction"]),
        max_soc_fraction=float(assumptions["battery"]["max_soc_fraction"]),
    )
    return smr_config, battery_config, assumptions["fossil"], st.session_state["fossil_table"]


def dataframe_download(df: pd.DataFrame, label: str, filename: str) -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=filename, mime="text/csv")


def parse_validation_table(summary: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(list(summary.items()), columns=["Metric", "Value"])


def render_plot(fig, explanation_title: str, explanation: str) -> None:
    st.pyplot(fig)
    st.caption(SOURCE_CAPTION)
    render_explanation_panel(explanation_title, explanation)


def resample_hourly(df: pd.DataFrame) -> pd.DataFrame:
    resampled = df.set_index("timestamp").resample("1h").mean(numeric_only=True).reset_index()
    if "timestamp_end" in df.columns:
        resampled["timestamp_end"] = resampled["timestamp"] + pd.Timedelta(hours=1)
    return resampled


def render_home() -> None:
    render_page_title(
        "Home",
        "Open the tool, understand the research purpose, and see how the analysis moves from real Cyprus data to SMR scenario results.",
    )
    render_info_box(
        "What is CySMR-Flex?",
        "CySMR-Flex is a research tool that tests how Small Modular Reactors could operate in the Cyprus electricity system when solar and wind generation are high.",
    )
    render_section_header("What question does the model answer?")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_info_box("Fossil reduction", "Can SMRs reduce fossil generation?")
    with c2:
        render_info_box("Operating mode", "Should SMRs operate constantly or flexibly?")
    with c3:
        render_info_box("Battery value", "Does battery storage reduce curtailment?")
    with c4:
        render_info_box("Future PV", "How does higher PV penetration affect system operation?")

    render_section_header("How the model works")
    st.markdown(
        """
        1. Load real Cyprus 2025 electricity data  
        2. Validate electricity demand, PV generation, wind generation and conventional generation  
        3. Create a baseline picture of the system  
        4. Add SMR operating scenarios  
        5. Calculate fossil fuel use, CO2 emissions and renewable curtailment  
        6. Compare scenarios and export results
        """
    )
    render_warning_box(
        "Important note",
        "The model is an operational energy-balance simulation. It does not perform nuclear safety analysis, licensing assessment, full market modelling, or transient grid stability analysis.",
    )
    raw_files = len(list_annual_candidates(Path("data_raw")))
    clean_available = "Yes" if st.session_state["cleaned_df"] is not None else "No"
    scenarios_run = len(st.session_state["scenario_results"])
    outputs_exist = sum(1 for item in OUTPUTS_DIR.rglob("*") if item.is_file())
    cols = st.columns(4)
    with cols[0]:
        render_kpi_card("Raw files detected", str(raw_files))
    with cols[1]:
        render_kpi_card("Clean dataset available", clean_available)
    with cols[2]:
        render_kpi_card("Scenarios run", str(scenarios_run))
    with cols[3]:
        render_kpi_card("Output files", str(outputs_exist))


def render_import_validation() -> None:
    render_page_title(
        "Data Import and Validation",
        "Load the Cyprus electricity data and check whether it is complete, consistent and suitable for simulation.",
    )
    render_info_box(
        "What this page does",
        "This page loads the annual Cyprus dataset, checks data quality, and warns you if records or timestamps appear to be missing.",
    )
    render_info_box(
        "Required main file",
        "The preferred input is the full-year 2025 Cyprus electricity system file. This gives 15-minute values for electricity demand, PV generation, wind generation and conventional generation.",
    )
    render_info_box(
        "Why validation matters",
        "Before running scenarios, the dataset must be checked for missing timestamps, duplicates, unrealistic values and correct time resolution.",
    )
    render_info_box(
        "Streamlit Cloud upload mode",
        "On Streamlit Cloud, upload the annual 2025 Excel file here. Large raw data files are intentionally not stored in the GitHub repository.",
    )
    render_info_box(
        "Data privacy and repository size",
        "Large TSOC Excel datasets are not included in the GitHub repository. This keeps the repository lightweight and avoids publishing raw data. Upload the file during the app session or run locally with files in data_raw/.",
    )
    annual_candidates = list_annual_candidates(Path("data_raw"))
    detected_default = detect_primary_annual_file(Path("data_raw"))
    candidate_names = ["<None>"] + [path.name for path in annual_candidates]
    default_index = candidate_names.index(detected_default.name) if detected_default and detected_default.name in candidate_names else 0
    selected_candidate = st.selectbox("Annual system generation file from data_raw", candidate_names, index=default_index)
    uploaded_annual = st.file_uploader("Upload annual 2025 generation file", type=["xls", "xlsx"], accept_multiple_files=False)
    secondary_uploads = st.file_uploader("Optional secondary export files for cross-checking", type=["xls", "xlsx"], accept_multiple_files=True)

    if st.button("Parse Annual 2025 System Generation File", type="primary"):
        try:
            if uploaded_annual is not None:
                cleaned, metadata = parse_annual_generation_file(io.BytesIO(uploaded_annual.read()), filename=uploaded_annual.name)
            elif selected_candidate != "<None>":
                cleaned, metadata = parse_annual_generation_file(Path("data_raw") / selected_candidate)
            else:
                cleaned, metadata = parse_primary_annual_file_from_raw()
            save_clean_annual_dataset(cleaned)
            summary = validation_summary(cleaned, file_type=metadata["file_type"], sheet_name=metadata["sheet_name"], source_file=metadata["source_file"])
            st.session_state["cleaned_df"] = cleaned
            st.session_state["annual_metadata"] = metadata
            st.session_state["validation"] = summary
            st.session_state["validation_df"] = parse_validation_table(summary)
            render_success_box("Parsing completed", "The annual Cyprus 2025 dataset was loaded and cleaned successfully.")
        except Exception as exc:
            logger.exception("Annual parse failed")
            render_warning_box("Parsing failed", f"The annual file could not be parsed. Please review the file structure and try again. Technical message: {exc}")

    if secondary_uploads and st.button("Parse Secondary Validation Files"):
        try:
            parsed_frames = []
            metadata_rows = []
            for upload in secondary_uploads:
                frame, meta = parse_secondary_export_file(io.BytesIO(upload.read()), file_name=upload.name)
                parsed_frames.append(frame)
                metadata_rows.append(meta)
            merged = merge_secondary_exports(parsed_frames)
            save_secondary_export_dataset(merged)
            st.session_state["secondary_exports"] = merged
            st.session_state["secondary_metadata"] = metadata_rows
            render_success_box("Secondary files parsed", "Secondary export files were parsed for cross-checking and supporting evidence.")
        except Exception as exc:
            logger.exception("Secondary parse failed")
            render_warning_box("Secondary parsing failed", f"The secondary export files could not be parsed. Technical message: {exc}")

    if st.session_state["cleaned_df"] is not None:
        summary = st.session_state["validation"]
        cols = st.columns(4)
        with cols[0]:
            render_kpi_card("Date range", f"{summary['date_range_start'].date()} to {summary['date_range_end'].date()}" if summary["date_range_start"] else "—")
        with cols[1]:
            render_kpi_card("Number of records", f"{summary['number_of_rows']:,}")
        with cols[2]:
            render_kpi_card("Detected timestep", str(summary["time_resolution_detected"]))
        with cols[3]:
            missing_status = "Good" if summary["missing_timestamps"] == 0 else f"{summary['missing_timestamps']} missing"
            render_kpi_card("Missing timestamp status", missing_status)
        cols2 = st.columns(4)
        with cols2[0]:
            render_kpi_card("Peak demand", f"{summary['peak_load_mw']:,.1f}", "MW")
        with cols2[1]:
            render_kpi_card("Peak PV", f"{summary['peak_pv_mw']:,.1f}", "MW")
        with cols2[2]:
            render_kpi_card("Peak wind", f"{summary['peak_wind_mw']:,.1f}", "MW")
        with cols2[3]:
            render_kpi_card("Annual electricity demand", f"{summary['load_mw_energy_mwh']:,.0f}", "MWh")
        render_section_header("Validation summary table", "This table gives the detailed validation results used to judge whether the dataset is ready for simulation.")
        st.dataframe(format_table_for_display(st.session_state["validation_df"]), use_container_width=True)
        render_section_header("Cleaned annual dataset preview")
        st.dataframe(format_table_for_display(st.session_state["cleaned_df"].head(20)), use_container_width=True)
        if summary["warnings"]:
            for warning in summary["warnings"]:
                render_warning_box("Validation warning", warning)
            render_explanation_panel(
                "What this means",
                "If the number of rows is lower than expected, some time periods may be missing. You can still run the model, but results should be treated with caution.",
                "The annual 2025 dataset is expected to contain roughly 35,040 rows at 15-minute resolution.",
            )
        else:
            render_success_box("Validation status", "The main checks did not find missing periods, duplicate timestamps, or major anomalies.")
        dataframe_download(st.session_state["cleaned_df"], "Download cleaned annual CSV", "cyprus_operational_2025_clean.csv")


def render_baseline_analysis() -> None:
    render_page_title(
        "Cyprus Baseline Analysis",
        "Understand how the real Cyprus electricity system operated in 2025 before any SMR scenario is applied.",
    )
    render_info_box(
        "What this page does",
        "This page describes the real Cyprus electricity system using the uploaded 2025 data. It shows how electricity demand is met by PV, wind and conventional generation before any SMR scenario is applied.",
    )
    df = st.session_state["cleaned_df"]
    if df is None:
        render_warning_box("No dataset loaded", "Parse the annual 2025 dataset first.")
        return
    baseline_df = add_residual_load(df)
    kpis = calculate_baseline_kpis(df)
    top = st.columns(4)
    key_cards = [
        ("Total electricity demand", f"{kpis['total_load_mwh']:,.0f}", "MWh", "Total electricity required across the full year."),
        ("PV generation", f"{kpis['total_pv_mwh']:,.0f}", "MWh", "Annual electricity supplied by PV generation."),
        ("Wind generation", f"{kpis['total_wind_mwh']:,.0f}", "MWh", "Annual electricity supplied by wind generation."),
        ("Conventional generation", f"{kpis['total_conventional_mwh']:,.0f}", "MWh", "Annual measured conventional generation from the dataset."),
    ]
    for col, (label, value, unit, help_text) in zip(top, key_cards):
        with col:
            render_kpi_card(label, value, unit, help_text)
    top2 = st.columns(4)
    more_cards = [
        ("RES share", f"{kpis['res_share_of_load_percent']:,.1f}", "%", "Share of annual electricity demand covered by PV and wind."),
        ("Peak demand", f"{kpis['peak_load_mw']:,.1f}", "MW", "Highest observed electricity demand."),
        ("Minimum residual demand", f"{kpis['minimum_residual_load_mw']:,.1f}", "MW", "Lowest demand remaining after PV and wind generation."),
        ("Maximum evening ramp", f"{kpis['average_evening_residual_ramp_mw']:,.1f}", "MW", "Average increase in residual demand from 17:00 to 21:00."),
    ]
    for col, (label, value, unit, help_text) in zip(top2, more_cards):
        with col:
            render_kpi_card(label, value, unit, help_text)

    render_plot(
        plot_time_series(baseline_df, ["load_mw", "pv_mw", "wind_mw", "conventional_mw"], "Cyprus Electricity Demand and Generation Across 2025"),
        "How to read this graph",
        "This graph shows how electricity demand and the main generation sources changed over the year. It gives a broad overview of the annual operating pattern.",
    )
    render_plot(
        plot_time_series(baseline_df.iloc[: 7 * 96], ["load_mw", "pv_mw", "wind_mw", "conventional_mw"], "Representative Week in the Cyprus Electricity System"),
        "What this representative week shows",
        "A short period makes it easier to see how demand, PV generation, wind generation, and conventional generation interact within a normal operating week.",
    )
    render_plot(
        plot_average_daily_profile(baseline_df),
        "Average Daily Profile",
        "This graph shows the typical daily pattern. PV generation rises around midday and falls in the evening. The evening period is important because conventional generation must increase when PV output drops.",
    )
    render_plot(
        plot_monthly_energy(baseline_df),
        "Monthly energy by source",
        "This graph shows how electricity demand and different generation sources change from month to month across the year.",
    )
    render_plot(
        plot_duration_curve(baseline_df, "load_mw", "Electricity Demand Duration Curve"),
        "Load duration curve",
        "A duration curve sorts values from highest to lowest. It helps identify how often high electricity demand occurs during the year.",
    )
    render_plot(
        plot_duration_curve(baseline_df, "residual_load_mw", "Residual Demand Duration Curve"),
        "Residual demand",
        "Residual demand is the electricity demand remaining after PV and wind have generated. This is the part of demand that must be covered by SMRs, storage or fossil generation.",
    )
    comparison = baseline_comparison(baseline_df)
    if not comparison.empty:
        render_plot(
            plot_time_series(comparison.iloc[: 7 * 96], ["conventional_mw", "residual_load_mw"], "Measured Conventional Generation Compared with Residual Demand"),
            "Why this comparison matters",
            "This comparison checks whether measured conventional generation broadly matches the electricity demand remaining after PV and wind output are subtracted.",
        )
    st.scatter_chart(baseline_df[["pv_mw", "residual_load_mw"]].rename(columns={"pv_mw": "PV Generation (MW)", "residual_load_mw": "Residual Demand (MW)"}))
    st.caption(SOURCE_CAPTION)
    render_explanation_panel(
        "PV generation versus residual demand",
        "This chart shows how stronger PV output is often associated with lower residual demand. It helps explain why midday conditions can create flexibility or curtailment challenges.",
    )
    render_section_header("Monthly summary table")
    st.dataframe(format_table_for_display(monthly_summary(df)), use_container_width=True)
    render_section_header("Daily statistics table")
    st.dataframe(format_table_for_display(daily_statistics(df).head(31)), use_container_width=True)
    ramps = evening_ramp_series(df)
    if not ramps.empty:
        render_section_header("Evening ramp table")
        st.dataframe(format_table_for_display(ramps.head(31)), use_container_width=True)


def render_assumptions() -> None:
    render_page_title(
        "Model Assumptions",
        "Review and edit the main technical assumptions that determine how the simulation behaves.",
    )
    render_info_box(
        "What this page does",
        "This page defines the main assumptions used by the simulation. These assumptions can be changed to test different technical conditions.",
    )
    assumptions = st.session_state["assumptions"]
    smr = assumptions["smr"]
    battery = assumptions["battery"]
    fossil = assumptions["fossil"]

    render_section_header("SMR Reference Design")
    render_explanation_panel(
        "Why this reference design is used",
        "The model uses a NuScale-type SMR as the reference because it is a real publicly documented modular light-water SMR design.",
        technical_text=f"Reference design: {smr['reference_design']}.",
    )
    c1, c2 = st.columns(2)
    with c1:
        smr["module_mw"] = st.number_input("Module capacity (MWe)", min_value=1.0, value=float(smr["module_mw"]), help=TERM_HELP["SMR"])
        smr["default_modules"] = st.number_input("Number of modules", min_value=1, max_value=6, value=int(smr["default_modules"]))
        smr["min_output_fraction"] = st.slider("Minimum stable output fraction", 0.0, 1.0, float(smr["min_output_fraction"]), 0.05, help=TERM_HELP["Minimum stable output"])
    with c2:
        smr["ramp_rate_fraction_per_hour"] = st.slider("Ramp rate fraction per hour", 0.01, 1.0, float(smr["ramp_rate_fraction_per_hour"]), 0.01, help=TERM_HELP["Ramp rate"])
        smr["allow_module_shutdown"] = st.checkbox("Allow module shutdown", value=bool(smr["allow_module_shutdown"]), help=TERM_HELP["Load-following"])
        total_capacity = smr["module_mw"] * smr["default_modules"]
        render_kpi_card("Total SMR capacity", f"{total_capacity:,.1f}", "MW")
        render_info_box("Plain-language definitions", "Minimum output = the lowest power level the SMR is allowed to operate at.<br>Ramp rate = how quickly the SMR can increase or decrease output.<br>Load-following = adjusting SMR output to follow residual electricity demand.")

    render_section_header("Battery Assumptions")
    render_explanation_panel(
        "Battery role",
        "The battery is used to absorb surplus generation and provide electricity during short deficits.",
        technical_text=TERM_HELP["Battery state of charge"],
    )
    c3, c4 = st.columns(2)
    with c3:
        battery["power_mw"] = st.number_input("Battery power (MW)", min_value=0.0, value=float(battery["power_mw"]))
        battery["energy_mwh"] = st.number_input("Battery energy (MWh)", min_value=0.0, value=float(battery["energy_mwh"]))
        battery["round_trip_efficiency"] = st.number_input("Battery round-trip efficiency", min_value=0.01, max_value=1.0, value=float(battery["round_trip_efficiency"]))
    with c4:
        battery["initial_soc_fraction"] = st.number_input("Initial state of charge fraction", min_value=0.0, max_value=1.0, value=float(battery["initial_soc_fraction"]))
        battery["min_soc_fraction"] = st.number_input("Minimum state of charge fraction", min_value=0.0, max_value=1.0, value=float(battery["min_soc_fraction"]))
        battery["max_soc_fraction"] = st.number_input("Maximum state of charge fraction", min_value=0.0, max_value=1.0, value=float(battery["max_soc_fraction"]))

    render_section_header("Fossil Fuel Assumptions")
    render_explanation_panel(
        "Fossil fuel and CO2 conversion",
        "The fossil model converts remaining fossil electricity generation into estimated fuel use and CO2 emissions.",
        technical_text=TERM_HELP["CO2 emissions estimate"],
    )
    fossil_mode_label = st.radio("Fossil calculation mode", ["Average fossil equivalent", "Technology-specific merit order"], horizontal=True)
    fossil["mode"] = "average" if fossil_mode_label.startswith("Average") else "technology-specific"
    fossil["average_efficiency"] = st.number_input("Average fossil efficiency", min_value=0.05, max_value=1.0, value=float(fossil["average_efficiency"]))
    fossil["emission_factor_kgco2_per_mwh_fuel"] = st.number_input("Emission factor (kgCO2/MWh fuel)", min_value=0.0, value=float(fossil["emission_factor_kgco2_per_mwh_fuel"]))
    fossil["lhv_mj_per_kg"] = st.number_input("Average fuel lower heating value (MJ/kg)", min_value=0.0, value=float(fossil["lhv_mj_per_kg"]))
    render_warning_box("Indicative values", "These fuel and emission values are indicative unless detailed unit-level fuel data are available.")
    st.session_state["fossil_table"] = st.data_editor(st.session_state["fossil_table"], use_container_width=True, num_rows="dynamic")
    c5, c6 = st.columns(2)
    if c5.button("Save assumptions"):
        save_json(assumptions, DEFAULT_ASSUMPTIONS_PATH)
        st.session_state["fossil_table"].to_csv(FOSSIL_ASSUMPTIONS_PATH, index=False)
        render_success_box("Assumptions saved", "The updated model assumptions were written to disk.")
    if c6.button("Reset to defaults"):
        st.session_state["assumptions"] = load_default_assumptions()
        st.session_state["fossil_table"] = pd.read_csv(FOSSIL_ASSUMPTIONS_PATH)
        st.rerun()


def scenario_definition_table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Scenario": list(SCENARIO_EXPLANATIONS.keys()),
            "Meaning": list(SCENARIO_EXPLANATIONS.values()),
        }
    )


def render_scenario_simulation() -> None:
    render_page_title(
        "Scenario Simulation",
        "Run the SMR and battery scenarios and compare how they change fossil generation, curtailment, and emissions.",
    )
    render_info_box(
        "What this page does",
        "This page applies the selected operating scenarios to the Cyprus dataset and produces comparable yearly results.",
    )
    df = st.session_state["cleaned_df"]
    if df is None:
        render_warning_box("No dataset loaded", "Parse the annual dataset first.")
        return
    render_section_header("Scenario definitions")
    st.dataframe(scenario_definition_table(), use_container_width=True)
    render_info_box("User guidance", "For a first run, select S1, S2, S3 and S4, keep the PV multiplier at 1.0, and run the simulation.")

    selected_scenarios = st.multiselect("Scenarios to run", ["S1", "S2", "S3", "S4"], default=["S1", "S2", "S3", "S4"])
    timestep_mode = st.radio("Time resolution for simulation", ["original 15-min", "hourly resample"], horizontal=True)
    preset = st.selectbox("Preset high-PV case", ["Current 2025", "PV +25%", "PV +50%", "PV +100%"])
    preset_values = {
        "Current 2025": (1.0, 1.0, 1.0),
        "PV +25%": (1.0, 1.25, 1.0),
        "PV +50%": (1.0, 1.50, 1.0),
        "PV +100%": (1.0, 2.0, 1.0),
    }
    load_default, pv_default, wind_default = preset_values[preset]
    load_multiplier = st.number_input("Electricity demand multiplier", min_value=0.0, value=float(load_default), step=0.05)
    pv_multiplier = st.number_input("PV multiplier", min_value=0.0, value=float(pv_default), step=0.05, help=TERM_HELP["PV"])
    wind_multiplier = st.number_input("Wind multiplier", min_value=0.0, value=float(wind_default), step=0.05)

    if pv_multiplier != 1.0:
        render_warning_box("PV multiplier is active", "PV multiplier changes the PV dataset to represent a future high-PV scenario. It is not measured historical operation.")

    if st.button("Run simulation", type="primary"):
        scenario_df = apply_multipliers(df, load_multiplier, pv_multiplier, wind_multiplier)
        st.session_state["active_pv_multiplier"] = pv_multiplier
        if timestep_mode == "hourly resample":
            scenario_df = resample_hourly(scenario_df)
        smr_config, battery_config, fossil_assumptions, tech_table = build_configs()
        run = run_all_scenarios(
            scenario_df,
            selected_scenarios,
            smr_config,
            battery_config,
            fossil_assumptions["mode"],
            fossil_assumptions,
            tech_table,
        )
        st.session_state["scenario_results"] = run["results"]
        st.session_state["summary_df"] = run["summary_df"]
        render_success_box("Simulation complete", "The selected scenarios were run successfully and the results are now available below and on the Results Dashboard page.")

    if st.session_state["summary_df"] is not None:
        render_section_header("Scenario summary table")
        render_explanation_panel(
            "How to read this table",
            "Lower fossil generation means less remaining demand supplied by fossil plants. Lower curtailment means more renewable electricity is used instead of wasted.",
        )
        st.dataframe(format_table_for_display(st.session_state["summary_df"]), use_container_width=True)
        chosen = st.selectbox("Scenario for dispatch plot", list(st.session_state["scenario_results"].keys()))
        period_days = st.slider("Selected period length (days from the start of the year)", 1, 14, 7)
        points_per_day = 24 if timestep_mode == "hourly resample" else 96
        dispatch_slice = st.session_state["scenario_results"][chosen].iloc[: period_days * points_per_day]
        render_plot(
            plot_dispatch_period(dispatch_slice, "Dispatch Behaviour During Selected Period"),
            "Dispatch interpretation",
            "This plot shows how electricity demand, renewable generation, SMR generation, fossil generation required, and battery behaviour interact over time.",
        )
        dataframe_download(st.session_state["summary_df"], "Download scenario summary CSV", "scenario_summary.csv")


def render_sensitivity() -> None:
    render_page_title(
        "Sensitivity Analysis",
        "Test whether the conclusions change when SMR size, flexibility, battery size, and PV penetration are varied.",
    )
    render_info_box(
        "What this page does",
        "Sensitivity analysis checks whether the conclusions are robust when key technical assumptions change.",
        icon="ℹ️",
    )
    df = st.session_state["cleaned_df"]
    if df is None:
        render_warning_box("No dataset loaded", "Parse the annual dataset first.")
        return
    modules = st.multiselect("SMR module counts", [2, 4, 6], default=[2, 4, 6])
    min_outputs = st.multiselect("Minimum output fractions", [0.2, 0.3, 0.5], default=[0.2, 0.3, 0.5])
    ramp_rates = st.multiselect("Ramp rate fractions per hour", [0.1, 0.2, 0.5], default=[0.1, 0.2, 0.5])
    pv_mults = st.multiselect("PV multipliers", [1.0, 1.25, 1.5, 2.0], default=[1.0, 1.25, 1.5, 2.0], help=TERM_HELP["Sensitivity analysis"])
    battery_labels = st.multiselect("Battery cases", ["none", "50/200", "100/400", "200/800"], default=["none", "100/400"])
    battery_map = {
        "none": {"power_mw": 0, "energy_mwh": 0},
        "50/200": {"power_mw": 50, "energy_mwh": 200},
        "100/400": {"power_mw": 100, "energy_mwh": 400},
        "200/800": {"power_mw": 200, "energy_mwh": 800},
    }
    if st.button("Run sensitivity analysis", type="primary"):
        smr_config, battery_config, fossil_assumptions, tech_table = build_configs()
        grid = {
            "modules": modules,
            "min_output_fractions": min_outputs,
            "ramp_rates": ramp_rates,
            "battery_sizes": [battery_map[label] for label in battery_labels],
            "pv_multipliers": pv_mults,
            "module_mw": smr_config.module_mw,
            "allow_module_shutdown": smr_config.allow_module_shutdown,
            "round_trip_efficiency": battery_config.round_trip_efficiency,
            "initial_soc_fraction": battery_config.initial_soc_fraction,
            "min_soc_fraction": battery_config.min_soc_fraction,
            "max_soc_fraction": battery_config.max_soc_fraction,
        }
        st.session_state["sensitivity_df"] = run_sensitivity_grid(df, grid, fossil_assumptions["mode"], fossil_assumptions, tech_table)
        render_success_box("Sensitivity analysis complete", "The model ran the selected parameter combinations and updated the summary below.")
    sensitivity_df = st.session_state["sensitivity_df"]
    if sensitivity_df is not None and not sensitivity_df.empty:
        st.dataframe(format_table_for_display(sensitivity_df), use_container_width=True)
        render_section_header("Best cases")
        st.write("Best for fossil reduction")
        st.dataframe(format_table_for_display(sensitivity_df.nlargest(1, "fossil_reduction_vs_S1_mwh")), use_container_width=True)
        st.write("Best for curtailment reduction")
        st.dataframe(format_table_for_display(sensitivity_df.nsmallest(1, "total_curtailment_mwh")), use_container_width=True)
        st.write("Best for CO2 reduction")
        st.dataframe(format_table_for_display(sensitivity_df.nlargest(1, "co2_reduction_vs_S1_tonnes")), use_container_width=True)
        render_plot(
            plot_sensitivity_scatter_or_heatmap(sensitivity_df),
            "Sensitivity interpretation",
            "This chart helps show whether larger SMRs, higher PV assumptions, or larger batteries tend to improve results.",
        )
        dataframe_download(sensitivity_df, "Download sensitivity CSV", "sensitivity_results.csv")


def render_results_dashboard() -> None:
    render_page_title(
        "Results Dashboard",
        "Compare scenario outcomes and identify which operating strategy performs best under the selected assumptions.",
    )
    summary_df = st.session_state["summary_df"]
    results = st.session_state["scenario_results"]
    if summary_df is None or summary_df.empty:
        render_warning_box("No scenario results available", "Run at least one scenario first.")
        return
    render_info_box("Main finding", interpret_scenario_summary(summary_df))
    for warning in check_result_consistency(summary_df):
        render_warning_box("Result consistency warning", warning)
    findings = generate_plain_language_findings(summary_df)
    if findings:
        render_explanation_panel("Supporting interpretation", "<br>".join(f"• {item}" for item in findings))

    latest = summary_df.sort_values("total_fossil_mwh").iloc[0]
    cards = st.columns(6)
    kpis = [
        ("Fossil generation required", latest["total_fossil_mwh"], "MWh", "Electricity still supplied by fossil units after PV, wind, SMR and battery."),
        ("Renewable curtailment", latest["total_curtailment_mwh"], "MWh", "Available generation that could not be used by the system."),
        ("Estimated CO2 emissions", latest["total_co2_tonnes"], "tonnes", "Indicative emissions from remaining fossil generation."),
        ("SMR generation", latest["total_smr_mwh"], "MWh", "Electricity supplied by the SMR in the selected scenario."),
        ("Renewable utilisation", latest["res_utilisation_percent"], "%", "Share of available PV and wind that is actually used."),
        ("Peak fossil requirement", latest["peak_fossil_needed_mw"], "MW", "Highest remaining fossil generation requirement at any time."),
    ]
    for col, (label, value, unit, help_text) in zip(cards, kpis):
        with col:
            display_value = f"{value:,.1f}" if unit in {"%", "MW"} else f"{value:,.0f}"
            render_kpi_card(label, display_value, unit, help_text)

    chart_titles = {
        "total_fossil_mwh": "Annual Fossil Generation Required by Scenario",
        "total_curtailment_mwh": "Annual Renewable Curtailment by Scenario",
        "total_co2_tonnes": "Estimated CO2 Emissions by Scenario",
        "total_fuel_mass_tonnes": "Estimated Fuel Use by Scenario",
    }
    for metric in ["total_fossil_mwh", "total_curtailment_mwh", "total_co2_tonnes", "total_fuel_mass_tonnes"]:
        render_plot(
            plot_kpi_bar(summary_df, metric),
            chart_titles[metric],
            "This comparison shows which operating strategy reduces fossil generation most effectively." if metric == "total_fossil_mwh" else "This comparison helps show how the selected scenarios differ on this annual performance indicator.",
        )

    chosen = st.selectbox("Scenario for detailed selected-period plot", list(results.keys()))
    render_plot(
        plot_dispatch_period(results[chosen].iloc[: 7 * 96], "Dispatch Behaviour During Selected Period"),
        "Dispatch behaviour during selected period",
        "This plot shows how demand, renewables, SMR generation, battery operation and fossil generation required interact over time.",
    )
    if "battery_soc_mwh" in results[chosen].columns and results[chosen]["battery_soc_mwh"].sum() > 0:
        render_plot(
            plot_battery_soc(results[chosen].iloc[: 7 * 96]),
            "Battery state of charge",
            "This plot shows how the battery fills and empties over time when it responds to system surpluses and deficits.",
        )
    best = identify_best_scenarios(summary_df)
    ranking = pd.DataFrame(
        {
            "Performance area": ["Best for fossil reduction", "Best for curtailment reduction", "Best for CO2 reduction", "Best overall balance"],
            "Scenario": [best.get("fossil_reduction"), best.get("curtailment"), best.get("co2"), best.get("overall_balance")],
        }
    )
    render_section_header("Scenario ranking")
    st.dataframe(ranking, use_container_width=True)
    st.dataframe(format_table_for_display(summary_df.sort_values(["total_fossil_mwh", "total_co2_tonnes"])), use_container_width=True)


def render_export_report() -> None:
    render_page_title(
        "Export and Report",
        "Export the cleaned dataset, scenario outputs, figures and a readable report for thesis writing and review.",
    )
    cleaned_df = st.session_state["cleaned_df"]
    summary_df = st.session_state["summary_df"]
    if cleaned_df is None:
        render_warning_box("No dataset loaded", "Parse the annual dataset first.")
        return
    if st.button("Generate exports", type="primary"):
        run_dir = create_timestamped_output_folder()
        save_dataframe_csv(cleaned_df, run_dir / "cyprus_operational_2025_clean.csv")
        save_json(st.session_state["validation"], run_dir / "validation_summary.json")
        save_json(st.session_state["assumptions"], run_dir / "assumptions_used.json")
        if summary_df is not None:
            export_scenario_results(st.session_state["scenario_results"], summary_df)
        if st.session_state["sensitivity_df"] is not None:
            save_dataframe_csv(st.session_state["sensitivity_df"], run_dir / "sensitivity_results.csv")
        workbook_frames = {"cleaned_dataset": cleaned_df}
        if summary_df is not None:
            workbook_frames["scenario_summary"] = summary_df
        for key, value in st.session_state["scenario_results"].items():
            workbook_frames[key] = value
        if st.session_state["sensitivity_df"] is not None:
            workbook_frames["sensitivity"] = st.session_state["sensitivity_df"]
        save_excel_workbook(workbook_frames, run_dir / "cysmr_flex_outputs.xlsx")
        export_human_readable_workbook(
            st.session_state["validation"],
            st.session_state["assumptions"],
            summary_df,
            st.session_state["sensitivity_df"],
        )
        baseline_df = add_residual_load(cleaned_df)
        plot_time_series(baseline_df, ["load_mw", "pv_mw", "wind_mw", "conventional_mw"], "Cyprus Electricity Demand and Generation Across 2025", FIGURES_DIR / "full_year_overview.png")
        plot_average_daily_profile(baseline_df, FIGURES_DIR / "average_daily_profile.png")
        plot_monthly_energy(baseline_df, FIGURES_DIR / "monthly_energy.png")
        if summary_df is not None and not summary_df.empty:
            plot_kpi_bar(summary_df, "total_fossil_mwh", FIGURES_DIR / "fossil_by_scenario.png")
        if st.session_state["scenario_results"]:
            first_key = next(iter(st.session_state["scenario_results"]))
            plot_dispatch_period(st.session_state["scenario_results"][first_key].iloc[: 7 * 96], "Dispatch Behaviour During Selected Period", FIGURES_DIR / f"{first_key.lower()}_dispatch.png")
        report_path = generate_markdown_report(st.session_state["validation"], st.session_state["assumptions"], summary_df, DEFAULT_REPORT_PATH)
        render_success_box("Exports generated", f"Files were exported successfully. Main markdown report: {report_path}")

    render_section_header("Available downloads")
    dataframe_download(cleaned_df, "Download cleaned dataset CSV", "cyprus_operational_2025_clean.csv")
    if summary_df is not None:
        dataframe_download(summary_df, "Download scenario summary CSV", "scenario_summary.csv")
    if st.session_state["sensitivity_df"] is not None:
        dataframe_download(st.session_state["sensitivity_df"], "Download sensitivity CSV", "sensitivity_results.csv")
    if DEFAULT_REPORT_PATH.exists():
        st.download_button("Download markdown report", DEFAULT_REPORT_PATH.read_text(encoding="utf-8"), file_name=DEFAULT_REPORT_PATH.name, mime="text/markdown")
    human_workbook = Path("outputs/reports/cysmr_flex_human_readable_results.xlsx")
    if human_workbook.exists():
        st.download_button("Download human-readable Excel workbook", human_workbook.read_bytes(), file_name=human_workbook.name, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    exported_figures = export_all_figures()
    if exported_figures:
        render_section_header("Exported figures")
        for figure in exported_figures:
            st.write(str(figure))


def render_methodology() -> None:
    render_page_title(
        "Methodology Notes",
        "Read the modelling method in plain language and understand what the tool does and does not cover.",
    )
    render_section_header("Data Source")
    st.write("The model uses Cyprus electricity system data containing electricity demand, PV generation, wind generation and conventional generation.")
    render_section_header("Time Resolution")
    st.write("The original data are at 15-minute resolution. The model can use the original resolution or resample to hourly values.")
    render_section_header("Dispatch Logic")
    st.markdown(
        """
        1. PV generation and wind generation are treated as available renewable generation.  
        2. SMR generation depends on the selected scenario.  
        3. The battery charges from surplus electricity and discharges during deficit periods.  
        4. Any remaining deficit becomes fossil generation required.  
        5. Any remaining surplus becomes renewable curtailment.
        """
    )
    render_section_header("Key Equations")
    st.code(
        "P_net(t) = P_load(t) - P_PV(t) - P_wind(t)\n"
        "Balance(t) = P_PV(t) + P_wind(t) + P_SMR(t) + P_batt_discharge(t) - P_load(t) - P_batt_charge(t)\n"
        "P_curtail(t) = max(0, Balance(t))\n"
        "P_fossil(t) = max(0, -Balance(t))\n"
        "P_SMR,min <= P_SMR(t) <= P_SMR,max\n"
        "abs(P_SMR(t) - P_SMR(t-1)) <= R_SMR\n"
        "E_fuel = E_fossil / eta_plant\n"
        "CO2 = E_fuel * EF\n"
        "SOC(t) = SOC(t-1) + eta_charge * P_charge(t) * dt - P_discharge(t) * dt / eta_discharge"
    )
    render_section_header("Limitations")
    st.markdown(
        """
        - No transient stability analysis  
        - No nuclear licensing analysis  
        - No detailed unit commitment  
        - Fossil fuel calculations are indicative  
        - Future PV multipliers are scenario assumptions
        """
    )
    render_section_header("Why this method is suitable")
    st.write("The 15-minute or hourly dispatch method is suitable because the research question concerns operational interaction between SMRs and variable renewable generation.")
    render_section_header("Glossary")
    glossary_df = pd.DataFrame({"Term": list(TERM_HELP.keys()), "Explanation": list(TERM_HELP.values())})
    st.dataframe(glossary_df, use_container_width=True)


def main() -> None:
    startup_checks()
    inject_global_styles()
    initialise_state()
    maybe_load_existing_dataset()
    page = st.sidebar.radio(
        "Navigation",
        [
            "Home",
            "Data Import and Validation",
            "Cyprus Baseline Analysis",
            "Model Assumptions",
            "Scenario Simulation",
            "Sensitivity Analysis",
            "Results Dashboard",
            "Export and Report",
            "Methodology Notes",
        ],
    )
    render_map = {
        "Home": render_home,
        "Data Import and Validation": render_import_validation,
        "Cyprus Baseline Analysis": render_baseline_analysis,
        "Model Assumptions": render_assumptions,
        "Scenario Simulation": render_scenario_simulation,
        "Sensitivity Analysis": render_sensitivity,
        "Results Dashboard": render_results_dashboard,
        "Export and Report": render_export_report,
        "Methodology Notes": render_methodology,
    }
    render_map[page]()


if __name__ == "__main__":
    main()

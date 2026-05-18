"""Export helpers for raw and human-readable outputs."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import FIGURES_DIR, OUTPUTS_DIR, REPORTS_DIR, SCENARIOS_DIR, TABLES_DIR, ensure_project_directories
from .ui_labels import SCENARIO_EXPLANATIONS, format_table_for_display


def save_dataframe_csv(df: pd.DataFrame, path: Path | str) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


def save_excel_workbook(dict_of_dfs: dict[str, pd.DataFrame], path: Path | str) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        for sheet_name, df in dict_of_dfs.items():
            df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    return output_path


def save_json(obj: Any, path: Path | str) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False, default=str)
    return output_path


def create_timestamped_output_folder() -> Path:
    ensure_project_directories()
    folder = OUTPUTS_DIR / f"run_{datetime.now():%Y%m%d_%H%M%S}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def export_scenario_results(results_dict: dict[str, pd.DataFrame], summary_df: pd.DataFrame) -> dict[str, Path]:
    exported: dict[str, Path] = {}
    exported["scenario_summary_csv"] = save_dataframe_csv(summary_df, TABLES_DIR / "scenario_summary.csv")
    for scenario_key, scenario_df in results_dict.items():
        exported[f"{scenario_key}_csv"] = save_dataframe_csv(scenario_df, SCENARIOS_DIR / f"{scenario_key}_results.csv")
    return exported


def export_human_readable_workbook(
    validation_summary: dict[str, Any] | None,
    assumptions: dict[str, Any],
    scenario_summary: pd.DataFrame | None,
    sensitivity_df: pd.DataFrame | None,
    output_path: Path | str | None = None,
) -> Path:
    """Create a presentation-friendly Excel workbook."""
    workbook_path = Path(output_path) if output_path else REPORTS_DIR / "cysmr_flex_human_readable_results.xlsx"
    readme = pd.DataFrame(
        {
            "Section": [
                "Read Me",
                "Dataset Summary",
                "Assumptions",
                "Scenario KPI Summary",
                "Scenario Definitions",
                "Fossil and CO2 Results",
                "Sensitivity Results",
            ],
            "Explanation": [
                "This workbook provides a human-readable summary of the CySMR-Flex results.",
                "Basic information about the loaded dataset and time coverage.",
                "Main technical assumptions used for the simulation.",
                "Headline results for each scenario using friendly labels.",
                "Plain-language description of what each scenario means.",
                "Fossil generation, fuel, and emissions indicators for interpretation.",
                "Sensitivity analysis results if that page has been run.",
            ],
        }
    )
    dataset_summary = pd.DataFrame(list((validation_summary or {}).items()), columns=["Metric", "Value"])
    assumptions_df = pd.json_normalize(assumptions, sep=".")
    scenario_defs = pd.DataFrame({"Scenario": list(SCENARIO_EXPLANATIONS.keys()), "Meaning": list(SCENARIO_EXPLANATIONS.values())})
    fossil_cols = [
        "scenario",
        "total_fossil_mwh",
        "total_fuel_energy_mwh",
        "total_fuel_mass_tonnes",
        "total_co2_tonnes",
    ]
    fossil_df = pd.DataFrame()
    if scenario_summary is not None and not scenario_summary.empty:
        fossil_df = format_table_for_display(scenario_summary[[col for col in fossil_cols if col in scenario_summary.columns]])
    sheets = {
        "Read Me": readme,
        "Dataset Summary": dataset_summary,
        "Assumptions": assumptions_df,
        "Scenario KPI Summary": format_table_for_display(scenario_summary) if scenario_summary is not None and not scenario_summary.empty else pd.DataFrame(),
        "Scenario Definitions": scenario_defs,
        "Fossil and CO2 Results": fossil_df,
    }
    if sensitivity_df is not None and not sensitivity_df.empty:
        sheets["Sensitivity Results"] = format_table_for_display(sensitivity_df)
    return save_excel_workbook(sheets, workbook_path)


def export_all_figures() -> list[Path]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(FIGURES_DIR.glob("*.png"))

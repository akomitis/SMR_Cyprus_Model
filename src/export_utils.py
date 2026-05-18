"""Export helpers for raw and human-readable outputs."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import FIGURES_DIR, OUTPUTS_DIR, REPORTS_DIR, SCENARIOS_DIR, TABLES_DIR, ensure_project_directories
from .table_formatting import format_dataframe_for_display


def save_dataframe_csv(df: pd.DataFrame, path: Path | str) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


def save_excel_workbook(dict_of_dfs: dict[str, pd.DataFrame], path: Path | str) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        workbook = writer.book
        header_format = workbook.add_format({"bold": True, "bg_color": "#DCE6F1", "border": 1})
        odd_format = workbook.add_format({"bg_color": "#F9FBFD"})
        even_format = workbook.add_format({"bg_color": "#FFFFFF"})
        for sheet_name, df in dict_of_dfs.items():
            export_df = df.copy()
            export_df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
            worksheet = writer.sheets[sheet_name[:31]]
            worksheet.freeze_panes(1, 0)
            for col_idx, column in enumerate(export_df.columns):
                worksheet.write(0, col_idx, column, header_format)
                column_values = [str(column)] + [str(value) for value in export_df[column].tolist()]
                width = min(max(len(value) for value in column_values) + 2, 40)
                worksheet.set_column(col_idx, col_idx, width)
            for row_idx in range(1, len(export_df) + 1):
                fmt = odd_format if row_idx % 2 else even_format
                worksheet.set_row(row_idx, cell_format=fmt)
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
    assumptions_used_df = summary_df.attrs.get("assumptions_used_df")
    scenario_definitions_df = summary_df.attrs.get("scenario_definitions_df")
    if isinstance(assumptions_used_df, pd.DataFrame) and not assumptions_used_df.empty:
        exported["scenario_assumptions_csv"] = save_dataframe_csv(assumptions_used_df, TABLES_DIR / "scenario_assumptions.csv")
    if isinstance(scenario_definitions_df, pd.DataFrame) and not scenario_definitions_df.empty:
        exported["scenario_definitions_csv"] = save_dataframe_csv(scenario_definitions_df, TABLES_DIR / "scenario_definitions.csv")
    for scenario_key, scenario_df in results_dict.items():
        exported[f"{scenario_key}_csv"] = save_dataframe_csv(scenario_df, SCENARIOS_DIR / f"{scenario_key}_results.csv")
    return exported


def export_human_readable_workbook(
    validation_summary: dict[str, Any] | None,
    assumptions: dict[str, Any],
    scenario_summary: pd.DataFrame | None,
    sensitivity_df: pd.DataFrame | None,
    *,
    balance_validation_df: pd.DataFrame | None = None,
    baseline_kpis_df: pd.DataFrame | None = None,
    fossil_by_technology: dict[str, pd.DataFrame] | None = None,
    ramping_df: pd.DataFrame | None = None,
    reserve_df: pd.DataFrame | None = None,
    grid_support_df: pd.DataFrame | None = None,
    contingency_df: pd.DataFrame | None = None,
    utilisation_df: pd.DataFrame | None = None,
    flexible_df: pd.DataFrame | None = None,
    cost_df: pd.DataFrame | None = None,
    score_df: pd.DataFrame | None = None,
    limitations_df: pd.DataFrame | None = None,
    curtailment_summary_df: pd.DataFrame | None = None,
    monthly_curtailment_df: pd.DataFrame | None = None,
    official_comparison_df: pd.DataFrame | None = None,
    res_capacity_df: pd.DataFrame | None = None,
    capacity_factor_df: pd.DataFrame | None = None,
    res_curtailment_context_df: pd.DataFrame | None = None,
    scenario_definitions_df: pd.DataFrame | None = None,
    assumptions_used_df: pd.DataFrame | None = None,
    core_thesis_df: pd.DataFrame | None = None,
    category_descriptions_df: pd.DataFrame | None = None,
    methodology_notes_df: pd.DataFrame | None = None,
    output_path: Path | str | None = None,
) -> Path:
    workbook_path = Path(output_path) if output_path else REPORTS_DIR / "cysmr_flex_human_readable_results.xlsx"
    readme = pd.DataFrame(
        {
            "Sheet": [
                "Read Me",
                "Dataset Summary",
                "Curtailment Summary",
                "Monthly Curtailment",
                "Installed RES Capacity",
                "Capacity Factors",
                "RES Curtailment Context",
                "Baseline KPIs",
                "Scenario Results",
                "Fossil and CO2",
                "Ramping",
                "Reserve Margin",
                "Synchronous Support",
                "Scenario Scores",
                "Scenario Definitions",
                "Assumptions Used",
                "Core Thesis Scenarios",
                "Category Descriptions",
                "Methodology Notes",
                "Assumptions",
                "Limitations",
            ],
            "Explanation": [
                "Overview of workbook contents and units.",
                "Summary of the loaded production dataset and validation checks.",
                "Summary of the official PV curtailment evidence loaded from PDF, CSV, or Excel.",
                "Monthly official curtailment pattern.",
                "Installed and approved renewable capacity assumptions used for context and plausibility checks.",
                "Accepted and estimated-available capacity-factor metrics.",
                "Combined accepted-generation and official-curtailment context for RES/PV interpretation.",
                "High-level annual baseline indicators.",
                "Main scenario comparison table.",
                "Fossil generation, fuel, and emissions information.",
                "Operational ramping indicators.",
                "Simplified reserve margin indicators.",
                "Screening-level synchronous-equivalent support indicators.",
                "Weighted scenario scoring results.",
                "Plain-language descriptions of the scenarios that were run.",
                "Runtime assumptions stored for each scenario.",
                "Recommended thesis scenarios for the main results chapter.",
                "Descriptions of the scenario categories used in the app.",
                "Short methodology notes explaining the scenario framework.",
                "Key assumptions used by the app.",
                "Model boundaries, interpretation cautions, and limitations.",
            ],
        }
    )
    readme_note = pd.DataFrame(
        {
            "Note": [
                "Fossil generation required means residual electricity that must still be supplied by fossil units under the selected scenario assumptions.",
                "Renewable curtailment means simulated surplus renewable or low-carbon generation that cannot be used by the system.",
                "Official curtailed PV energy comes from official curtailment reports and is used for validation, not as a direct replacement for simulated scenario curtailment outputs.",
            ]
        }
    )
    dataset_summary = pd.DataFrame(list((validation_summary or {}).items()), columns=["Metric", "Value"])
    assumptions_df = pd.json_normalize(assumptions, sep=".")
    fossil_df = pd.concat(fossil_by_technology.values(), ignore_index=True) if fossil_by_technology else pd.DataFrame()
    sheets = {
        "Read Me": pd.concat([readme, pd.DataFrame([{}]), readme_note], ignore_index=True),
        "Dataset Summary": format_dataframe_for_display(dataset_summary, "dataset_summary"),
        "Curtailment Summary": format_dataframe_for_display(curtailment_summary_df, "curtailment_summary") if curtailment_summary_df is not None and not curtailment_summary_df.empty else pd.DataFrame(),
        "Monthly Curtailment": format_dataframe_for_display(monthly_curtailment_df, "monthly_curtailment") if monthly_curtailment_df is not None and not monthly_curtailment_df.empty else pd.DataFrame(),
        "Installed RES Capacity": format_dataframe_for_display(res_capacity_df, "res_capacity") if res_capacity_df is not None and not res_capacity_df.empty else pd.DataFrame(),
        "Capacity Factors": format_dataframe_for_display(capacity_factor_df, "capacity_factors") if capacity_factor_df is not None and not capacity_factor_df.empty else pd.DataFrame(),
        "RES Curtailment Context": format_dataframe_for_display(res_curtailment_context_df, "res_curtailment_context") if res_curtailment_context_df is not None and not res_curtailment_context_df.empty else pd.DataFrame(),
        "Baseline KPIs": format_dataframe_for_display(baseline_kpis_df, "baseline_kpis") if baseline_kpis_df is not None and not baseline_kpis_df.empty else pd.DataFrame(),
        "Scenario Results": format_dataframe_for_display(scenario_summary, "scenario_results") if scenario_summary is not None and not scenario_summary.empty else pd.DataFrame(),
        "Fossil and CO2": format_dataframe_for_display(fossil_df, "fossil") if not fossil_df.empty else pd.DataFrame(),
        "Ramping": format_dataframe_for_display(ramping_df, "ramping") if ramping_df is not None and not ramping_df.empty else pd.DataFrame(),
        "Reserve Margin": format_dataframe_for_display(reserve_df, "reserve") if reserve_df is not None and not reserve_df.empty else pd.DataFrame(),
        "Synchronous Support": format_dataframe_for_display(grid_support_df, "grid_support") if grid_support_df is not None and not grid_support_df.empty else pd.DataFrame(),
        "Scenario Scores": format_dataframe_for_display(score_df, "scores") if score_df is not None and not score_df.empty else pd.DataFrame(),
        "Scenario Definitions": format_dataframe_for_display(scenario_definitions_df, "scenario_definitions") if scenario_definitions_df is not None and not scenario_definitions_df.empty else pd.DataFrame(),
        "Assumptions Used": format_dataframe_for_display(assumptions_used_df, "assumptions_used") if assumptions_used_df is not None and not assumptions_used_df.empty else pd.DataFrame(),
        "Core Thesis Scenarios": format_dataframe_for_display(core_thesis_df, "core_thesis") if core_thesis_df is not None and not core_thesis_df.empty else pd.DataFrame(),
        "Category Descriptions": format_dataframe_for_display(category_descriptions_df, "scenario_categories") if category_descriptions_df is not None and not category_descriptions_df.empty else pd.DataFrame(),
        "Methodology Notes": methodology_notes_df if methodology_notes_df is not None else pd.DataFrame(),
        "Official Comparison": format_dataframe_for_display(official_comparison_df, "official_comparison") if official_comparison_df is not None and not official_comparison_df.empty else pd.DataFrame(),
        "Assumptions": assumptions_df,
        "Limitations": limitations_df if limitations_df is not None else pd.DataFrame({"Limitation": ["This is a simplified operational energy-balance model rather than a full engineering feasibility study."]}),
    }
    return save_excel_workbook(sheets, workbook_path)


def export_all_figures() -> list[Path]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(FIGURES_DIR.glob("*.png"))

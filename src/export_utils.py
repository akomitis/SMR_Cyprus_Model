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
    *,
    balance_validation_df: pd.DataFrame | None = None,
    baseline_kpis_df: pd.DataFrame | None = None,
    fossil_by_technology: dict[str, pd.DataFrame] | None = None,
    ramping_df: pd.DataFrame | None = None,
    reserve_df: pd.DataFrame | None = None,
    contingency_df: pd.DataFrame | None = None,
    utilisation_df: pd.DataFrame | None = None,
    flexible_df: pd.DataFrame | None = None,
    cost_df: pd.DataFrame | None = None,
    score_df: pd.DataFrame | None = None,
    limitations_df: pd.DataFrame | None = None,
    output_path: Path | str | None = None,
) -> Path:
    """Create a presentation-friendly Excel workbook."""
    workbook_path = Path(output_path) if output_path else REPORTS_DIR / "cysmr_flex_human_readable_results.xlsx"
    readme = pd.DataFrame(
        {
            "Sheet": [
                "Read Me",
                "Dataset Summary",
                "Balance Validation",
                "Baseline KPIs",
                "Scenario Summary",
                "Fossil and CO2",
                "Ramping KPIs",
                "Reserve Margin",
                "Contingency",
                "SMR Utilisation",
                "Sensitivity",
                "Flexible Demand",
                "Cost Context",
                "Scenario Scores",
                "Assumptions",
                "Limitations",
            ],
            "Explanation": [
                "Overview of workbook contents and units.",
                "Summary of the loaded dataset and data quality checks.",
                "Comparison of measured conventional generation with calculated residual demand.",
                "High-level annual baseline indicators.",
                "Main scenario KPI table.",
                "Fossil generation, fuel and CO2 indicators.",
                "Operational ramping indicators.",
                "Simplified reserve margin indicators.",
                "Simple contingency indicators for discussion.",
                "SMR output and utilisation metrics.",
                "Sensitivity analysis results if run.",
                "Optional flexible demand indicators.",
                "Indicative operational cost context.",
                "Weighted scenario scoring results.",
                "Key assumptions used by the app.",
                "Model boundaries and interpretation limits.",
            ],
        }
    )
    dataset_summary = pd.DataFrame(list((validation_summary or {}).items()), columns=["Metric", "Value"])
    assumptions_df = pd.json_normalize(assumptions, sep=".")
    scenario_defs = pd.DataFrame({"Scenario": list(SCENARIO_EXPLANATIONS.keys()), "Meaning": list(SCENARIO_EXPLANATIONS.values())})
    fossil_df = pd.concat(fossil_by_technology.values(), ignore_index=True) if fossil_by_technology else pd.DataFrame()
    sheets = {
        "Read Me": readme,
        "Dataset Summary": dataset_summary,
        "Balance Validation": format_table_for_display(balance_validation_df) if balance_validation_df is not None and not balance_validation_df.empty else pd.DataFrame(),
        "Baseline KPIs": format_table_for_display(baseline_kpis_df) if baseline_kpis_df is not None and not baseline_kpis_df.empty else pd.DataFrame(),
        "Scenario Summary": format_table_for_display(scenario_summary) if scenario_summary is not None and not scenario_summary.empty else pd.DataFrame(),
        "Fossil and CO2": format_table_for_display(fossil_df) if not fossil_df.empty else pd.DataFrame(),
        "Ramping KPIs": format_table_for_display(ramping_df) if ramping_df is not None and not ramping_df.empty else pd.DataFrame(),
        "Reserve Margin": format_table_for_display(reserve_df) if reserve_df is not None and not reserve_df.empty else pd.DataFrame(),
        "Contingency": format_table_for_display(contingency_df) if contingency_df is not None and not contingency_df.empty else pd.DataFrame(),
        "SMR Utilisation": format_table_for_display(utilisation_df) if utilisation_df is not None and not utilisation_df.empty else pd.DataFrame(),
        "Sensitivity": format_table_for_display(sensitivity_df) if sensitivity_df is not None and not sensitivity_df.empty else pd.DataFrame(),
        "Flexible Demand": format_table_for_display(flexible_df) if flexible_df is not None and not flexible_df.empty else pd.DataFrame(),
        "Cost Context": format_table_for_display(cost_df) if cost_df is not None and not cost_df.empty else pd.DataFrame(),
        "Scenario Scores": format_table_for_display(score_df) if score_df is not None and not score_df.empty else pd.DataFrame(),
        "Assumptions": assumptions_df,
        "Limitations": limitations_df if limitations_df is not None else pd.DataFrame({"Limitation": ["This is a simplified operational energy-balance model rather than a full engineering feasibility study."]}),
        "Scenario Defs": scenario_defs,
    }
    return save_excel_workbook(sheets, workbook_path)


def export_all_figures() -> list[Path]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(FIGURES_DIR.glob("*.png"))

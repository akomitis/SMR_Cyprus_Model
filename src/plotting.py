"""Matplotlib plotting functions with human-readable labels."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .baseline_analysis import average_daily_profile, monthly_summary
from .ui_labels import KPI_LABELS, prettify_label

plt.style.use("seaborn-v0_8-whitegrid")

COLOR_MAP = {
    "load_mw": "#222222",
    "pv_mw": "#2E7D32",
    "wind_mw": "#00897B",
    "conventional_mw": "#C75B12",
    "residual_load_mw": "#5B4BB7",
    "smr_mw": "#5B4BB7",
    "fossil_needed_mw": "#C75B12",
    "battery_charge_mw": "#1976D2",
    "battery_discharge_mw": "#64B5F6",
    "curtailment_mw": "#D32F2F",
    "flexible_demand_mw": "#6A1B9A",
    "reserve_margin_percent": "#455A64",
    "co2_tonnes": "#795548",
}


def _finalise_figure(fig: plt.Figure, output_path: Path | str | None = None) -> plt.Figure:
    fig.tight_layout()
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=220, bbox_inches="tight")
    return fig


def _scenario_axis_labels(summary_df: pd.DataFrame) -> pd.Series:
    if "scenario_short_name" in summary_df.columns:
        return summary_df["scenario_short_name"]
    if "scenario_name" in summary_df.columns:
        return summary_df["scenario_name"]
    return summary_df["scenario"]


def plot_time_series(df: pd.DataFrame, columns: list[str], title: str, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.8))
    for column in columns:
        if column in df.columns:
            ax.plot(df["timestamp"], df[column], label=prettify_label(column), color=COLOR_MAP.get(column))
    ax.set_title(title)
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_average_daily_profile(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    profile = average_daily_profile(df)
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for column in [c for c in profile.columns if c.endswith("_mw")]:
        ax.plot(profile["hour_of_day"], profile[column], label=prettify_label(column), color=COLOR_MAP.get(column))
    ax.set_title("Typical Daily Profile of Electricity Demand and Generation")
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_monthly_energy(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    monthly = monthly_summary(df)
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for column in ["load_mwh", "pv_mwh", "wind_mwh", "conventional_mwh"]:
        if column in monthly.columns:
            source_col = column.replace("_mwh", "_mw")
            ax.plot(monthly["month"], monthly[column], marker="o", label=prettify_label(column), color=COLOR_MAP.get(source_col))
    ax.set_title("Monthly Electricity Demand and Generation")
    ax.set_xlabel("Month")
    ax.set_ylabel("Energy (MWh)")
    ax.tick_params(axis="x", rotation=45)
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_duration_curve(df: pd.DataFrame, column: str, title: str, output_path: Path | str | None = None) -> plt.Figure:
    values = df[column].fillna(0).sort_values(ascending=False).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(range(1, len(values) + 1), values, color=COLOR_MAP.get(column, "#17324D"))
    ax.set_title(title)
    ax.set_xlabel("Sorted Time Intervals")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_dispatch_period(df: pd.DataFrame, title: str, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 5.2))
    for column in ["load_mw", "pv_mw", "wind_mw", "smr_mw", "fossil_needed_mw", "battery_charge_mw", "battery_discharge_mw", "curtailment_mw", "flexible_demand_mw"]:
        if column in df.columns:
            ax.plot(df["timestamp"], df[column], label=prettify_label(column), color=COLOR_MAP.get(column))
    ax.set_title(title)
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_kpi_bar(summary_df: pd.DataFrame, metric: str, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.8, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df[metric], color="#C75B12")
    ax.set_title(KPI_LABELS.get(metric, prettify_label(metric)))
    ylabel = "Energy (MWh)"
    if "co2" in metric:
        ylabel = "Estimated CO2 Emissions (tCO2)"
    elif "percent" in metric:
        ylabel = "Percent (%)"
    elif "mw" in metric:
        ylabel = "Power (MW)"
    elif "tonnes" in metric:
        ylabel = "Tonnes"
    elif "eur" in metric:
        ylabel = "EUR"
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", rotation=15)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_battery_soc(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 3.8))
    ax.plot(df["timestamp"], df["battery_soc_mwh"], color="#1976D2")
    ax.set_title("Battery State of Charge During Selected Period")
    ax.set_xlabel("Time")
    ax.set_ylabel("Stored Energy (MWh)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_sensitivity_scatter_or_heatmap(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.8, 5.0))
    scatter = ax.scatter(df["modules"], df["fossil_reduction_vs_S1_mwh"], c=df["pv_multiplier"], s=(df["battery_energy_mwh"].fillna(0) + 80), cmap="viridis", alpha=0.85)
    ax.set_title("Sensitivity Results Across SMR Size, PV Level, and Battery Size")
    ax.set_xlabel("Number of SMR Modules")
    ax.set_ylabel("Fossil Generation Reduction vs Reference (MWh)")
    ax.grid(True, alpha=0.25)
    fig.colorbar(scatter, ax=ax, label="PV Multiplier")
    return _finalise_figure(fig, output_path)


def plot_system_balance_validation(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
    axes[0].plot(df["timestamp"], df["conventional_mw"], label="Measured Conventional Generation", color=COLOR_MAP["conventional_mw"])
    axes[0].plot(df["timestamp"], df["calculated_residual_mw"], label="Calculated Residual Demand", color=COLOR_MAP["residual_load_mw"])
    axes[0].legend(fontsize=8)
    axes[0].set_ylabel("MW")
    axes[0].set_title("System Balance Validation")
    axes[1].plot(df["timestamp"], df["conventional_balance_difference_mw"], color="#D32F2F")
    axes[1].set_ylabel("Difference (MW)")
    axes[2].scatter(df["calculated_residual_mw"], df["conventional_mw"], alpha=0.3, color="#5B4BB7")
    axes[2].set_xlabel("Calculated Residual Demand (MW)")
    axes[2].set_ylabel("Measured Conventional Generation (MW)")
    return _finalise_figure(fig, output_path)


def plot_ramp_duration_curve(ramp_series: pd.Series, title: str = "Residual Demand Ramp Duration Curve", output_path: Path | str | None = None) -> plt.Figure:
    values = ramp_series.abs().sort_values(ascending=False).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(range(1, len(values) + 1), values, color="#5B4BB7")
    ax.set_title(title)
    ax.set_xlabel("Sorted Time Intervals")
    ax.set_ylabel("Ramp Magnitude (MW)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_evening_ramp_distribution(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4.6))
    source_col = "evening_ramp_mw" if "evening_ramp_mw" in df.columns else "evening_residual_ramp_mw"
    ax.hist(df[source_col], bins=30, color="#C75B12", alpha=0.8)
    ax.set_title("Distribution of Daily Evening Residual Demand Ramps")
    ax.set_xlabel("Evening Ramp (MW)")
    ax.set_ylabel("Number of Days")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_smr_availability(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.plot(df["timestamp"], df["available_smr_capacity_mw"], label="Available SMR Capacity", color="#5B4BB7")
    if "smr_mw" in df.columns:
        ax.plot(df["timestamp"], df["smr_mw"], label="SMR Output", color="#1976D2")
    ax.set_title("SMR Availability and Output")
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.legend()
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_smr_output_duration_curve(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    return plot_duration_curve(df, "smr_mw", "SMR Output Duration Curve", output_path)


def plot_reserve_margin(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.plot(df["timestamp"], df["reserve_margin_percent"], color="#455A64")
    ax.axhline(15, color="#C75B12", linestyle="--", label="15% reference level")
    ax.set_title("Reserve Margin Over Time")
    ax.set_xlabel("Time")
    ax.set_ylabel("Reserve Margin (%)")
    ax.legend()
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_contingency_comparison(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.bar(df["modules"], df["largest_smr_contingency_mw"], color="#5B4BB7")
    ax.set_title("Largest SMR Contingency by Module Case")
    ax.set_xlabel("Number of Modules")
    ax.set_ylabel("Largest Single SMR Module Loss (MW)")
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_synchronous_support(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.plot(df["timestamp"], df["synchronous_support_share_percent"], color="#0277BD")
    ax.axhline(25, color="#C75B12", linestyle="--", label="25% screening threshold")
    ax.set_title("Synchronous-Equivalent Support Share Over Time")
    ax.set_xlabel("Time")
    ax.set_ylabel("Support Share (%)")
    ax.legend()
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_fossil_by_technology(df: pd.DataFrame, value_col: str = "dispatch_mwh", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10, 4.6))
    labels = df["technology"] if "technology" in df.columns else df["fuel_type"]
    ax.bar(labels, df[value_col], color="#C75B12")
    ax.set_title(f"{prettify_label(value_col)} by Technology")
    ax.set_ylabel(prettify_label(value_col))
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_flexible_demand_utilisation(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.plot(df["timestamp"], df["flexible_demand_mw"], color="#6A1B9A")
    ax.set_title("Flexible Demand Utilisation Over Time")
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_scenario_scores(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    label_col = "scenario_name" if "scenario_name" in df.columns else "scenario"
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.bar(df[label_col], df["weighted_total_score"], color="#1F5A85")
    ax.set_title("Weighted Scenario Score")
    ax.set_xlabel("Scenario")
    ax.set_ylabel("Score (0 to 100)")
    ax.tick_params(axis="x", rotation=15)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_monthly_curtailment(monthly_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax1 = plt.subplots(figsize=(11, 4.8))
    ax1.bar(monthly_df["month"], monthly_df["curtailed_pv_energy_mwh"], color="#D32F2F", alpha=0.85, label="Official Curtailed RES/PV Energy")
    ax1.set_title("Monthly Official RES/PV Curtailment")
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Official Curtailed RES/PV Energy (MWh)")
    ax1.tick_params(axis="x", rotation=40)
    ax1.grid(True, axis="y", alpha=0.25)
    ax2 = ax1.twinx()
    ax2.plot(monthly_df["month"], monthly_df["weighted_curtailment_rate_percent"], color="#1F5A85", marker="o", label="Weighted Curtailment Rate")
    ax2.set_ylabel("Curtailment Rate (%)")
    lines, labels = [], []
    for axis in [ax1, ax2]:
        handles, legend_labels = axis.get_legend_handles_labels()
        lines.extend(handles)
        labels.extend(legend_labels)
    ax1.legend(lines, labels, loc="upper left", fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_official_vs_simulated_curtailment(compare_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10, 4.8))
    x = range(len(compare_df))
    official_col = "official_curtailed_res_pv_mwh" if "official_curtailed_res_pv_mwh" in compare_df.columns else "official_curtailed_pv_mwh"
    ax.bar([i - 0.2 for i in x], compare_df[official_col], width=0.4, color="#D32F2F", label="Official 2025 RES/PV Curtailment")
    ax.bar([i + 0.2 for i in x], compare_df["simulated_curtailment_mwh"], width=0.4, color="#5B4BB7", label="Simulated Curtailment")
    ax.set_xticks(list(x))
    ax.set_xticklabels(compare_df["scenario"], rotation=20)
    ax.set_title("Official Curtailment Compared with Simulated Scenario Curtailment")
    ax.set_ylabel("Curtailment Energy (MWh)")
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend(fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_curtailment_daily_series(curtailment_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(curtailment_df["date"], curtailment_df["curtailed_pv_energy_mwh"], color="#D32F2F", marker="o", linewidth=1.2, markersize=3)
    ax.set_title("Daily Official RES/PV Curtailment During Reported Curtailment Days")
    ax.set_xlabel("Date")
    ax.set_ylabel("Official Curtailed RES/PV Energy (MWh)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_capacity_factor_comparison(capacity_factor_summary: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    labels = [
        "Accepted PV Capacity Factor",
        "Estimated Available PV Capacity Factor",
        "Accepted Wind Capacity Factor",
    ]
    values = [
        float(capacity_factor_summary.iloc[0].get("accepted_pv_capacity_factor_percent", 0) or 0),
        float(capacity_factor_summary.iloc[0].get("estimated_available_pv_capacity_factor_percent", 0) or 0),
        float(capacity_factor_summary.iloc[0].get("accepted_wind_capacity_factor_percent", 0) or 0),
    ]
    colors = ["#2E7D32", "#66BB6A", "#00897B"]
    ax.bar(labels, values, color=colors)
    ax.set_title("Capacity Factor Comparison")
    ax.set_ylabel("Capacity Factor (%)")
    ax.tick_params(axis="x", rotation=12)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_res_capacity_breakdown(assumptions, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    labels = ["PV Distribution", "Wind Distribution", "Wind Transmission", "Biomass Distribution", "Additional Approved RES"]
    values = [
        float(assumptions.installed_pv_distribution_mw),
        float(assumptions.installed_wind_distribution_mw),
        float(assumptions.installed_wind_transmission_mw),
        float(assumptions.installed_biomass_distribution_mw),
        float(assumptions.approved_additional_res_distribution_mw),
    ]
    ax.bar(labels, values, color=["#2E7D32", "#00897B", "#26A69A", "#8BC34A", "#90CAF9"])
    ax.set_title("Installed and Approved RES Capacity Context")
    ax.set_ylabel("Capacity (MW)")
    ax.tick_params(axis="x", rotation=15)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_fossil_generation_comparison(summary_df: pd.DataFrame, unit_divisor: float = 1.0, unit_label: str = "MWh", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df["total_fossil_mwh"] / unit_divisor, color="#C75B12")
    ax.set_title("Annual Fossil Generation Required by Scenario")
    ax.set_ylabel(f"Fossil Generation Required ({unit_label}/year)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_curtailment_comparison(summary_df: pd.DataFrame, unit_divisor: float = 1.0, unit_label: str = "MWh", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df["total_curtailment_mwh"] / unit_divisor, color="#D32F2F")
    ax.set_title("Annual Renewable Curtailment by Scenario")
    ax.set_ylabel(f"Renewable Curtailment ({unit_label}/year)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_co2_comparison(summary_df: pd.DataFrame, unit_divisor: float = 1.0, unit_label: str = "tCO2", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df["total_co2_tonnes"] / unit_divisor, color="#795548")
    ax.set_title("Estimated CO2 Emissions by Scenario")
    ax.set_ylabel(f"Estimated CO2 Emissions ({unit_label}/year)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_res_utilisation_comparison(summary_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df["res_utilisation_percent"], color="#2E7D32")
    ax.set_title("RES Utilisation Rate by Scenario")
    ax.set_ylabel("RES Utilisation (%)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_smr_utilisation_comparison(summary_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(_scenario_axis_labels(summary_df), summary_df["smr_utilisation_percent"], color="#5B4BB7")
    ax.set_title("SMR Utilisation by Scenario")
    ax.set_ylabel("SMR Utilisation (%)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_generation_mix_stacked(summary_df: pd.DataFrame, unit_divisor: float = 1.0, unit_label: str = "MWh", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10.5, 5.0))
    labels = _scenario_axis_labels(summary_df)
    pv = summary_df.get("total_pv_mwh", pd.Series(0.0, index=summary_df.index)) / unit_divisor
    wind = summary_df.get("total_wind_mwh", pd.Series(0.0, index=summary_df.index)) / unit_divisor
    smr = summary_df.get("total_smr_mwh", pd.Series(0.0, index=summary_df.index)) / unit_divisor
    fossil = summary_df.get("total_fossil_mwh", pd.Series(0.0, index=summary_df.index)) / unit_divisor
    battery = summary_df.get("total_battery_discharge_mwh", pd.Series(0.0, index=summary_df.index)) / unit_divisor
    ax.bar(labels, pv, color="#2E7D32", label="PV / RES Used")
    ax.bar(labels, wind, bottom=pv, color="#00897B", label="Wind Used")
    ax.bar(labels, smr, bottom=pv + wind, color="#5B4BB7", label="SMR Generation")
    ax.bar(labels, fossil, bottom=pv + wind + smr, color="#C75B12", label="Fossil Generation")
    ax.bar(labels, battery, bottom=pv + wind + smr + fossil, color="#1976D2", label="Battery Discharge")
    ax.set_title("Annual Generation Mix by Scenario")
    ax.set_ylabel(f"Energy ({unit_label}/year)")
    ax.tick_params(axis="x", rotation=20)
    ax.legend(fontsize=8, ncol=2)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_fossil_reduction_vs_curtailment_scatter(summary_df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.8, 5.0))
    labels = _scenario_axis_labels(summary_df)
    ax.scatter(summary_df["total_fossil_mwh"], summary_df["total_curtailment_mwh"], color="#1F5A85", s=70)
    for x, y, label in zip(summary_df["total_fossil_mwh"], summary_df["total_curtailment_mwh"], labels):
        ax.annotate(str(label), (x, y), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.set_title("Fossil Reduction vs Curtailment")
    ax.set_xlabel("Fossil Generation Required (MWh/year)")
    ax.set_ylabel("Renewable Curtailment (MWh/year)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)

"""Matplotlib plotting functions with human-readable labels."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .baseline_analysis import average_daily_profile, monthly_summary
from .ui_labels import COLUMN_LABELS, KPI_LABELS, prettify_label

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
}


def _finalise_figure(fig: plt.Figure, output_path: Path | str | None = None) -> plt.Figure:
    fig.tight_layout()
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=220, bbox_inches="tight")
    return fig


def plot_time_series(df: pd.DataFrame, columns: list[str], title: str, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.6))
    for column in columns:
        if column in df.columns:
            ax.plot(df["timestamp"], df[column], label=COLUMN_LABELS.get(column, column), color=COLOR_MAP.get(column))
    ax.set_title(title)
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_average_daily_profile(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    profile = average_daily_profile(df)
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for column in [c for c in profile.columns if c.endswith("_mw")]:
        ax.plot(profile["hour_of_day"], profile[column], label=COLUMN_LABELS.get(column, column), color=COLOR_MAP.get(column))
    ax.set_title("Typical Daily Profile of Electricity Demand and Generation")
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_monthly_energy(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    monthly = monthly_summary(df)
    fig, ax = plt.subplots(figsize=(11, 4.6))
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
    fig, ax = plt.subplots(figsize=(10, 4.6))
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
            ax.plot(df["timestamp"], df[column], label=COLUMN_LABELS.get(column, column), color=COLOR_MAP.get(column))
    ax.set_title(title)
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    return _finalise_figure(fig, output_path)


def plot_kpi_bar(summary_df: pd.DataFrame, metric: str, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    ax.bar(summary_df["scenario"], summary_df[metric], color="#C75B12")
    ax.set_title(KPI_LABELS.get(metric, prettify_label(metric)))
    ylabel = "Energy (MWh)"
    if "co2" in metric:
        ylabel = "Tonnes CO2"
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
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(range(1, len(values) + 1), values, color="#5B4BB7")
    ax.set_title(title)
    ax.set_xlabel("Sorted Time Intervals")
    ax.set_ylabel("Ramp Magnitude (MW)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_evening_ramp_distribution(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(df["evening_ramp_mw"], bins=30, color="#C75B12", alpha=0.8)
    ax.set_title("Distribution of Daily Evening Residual Demand Ramps")
    ax.set_xlabel("Evening Ramp (MW)")
    ax.set_ylabel("Number of Days")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_smr_availability(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.5))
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
    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.plot(df["timestamp"], df["reserve_margin_percent"], color="#455A64")
    ax.axhline(15, color="#C75B12", linestyle="--", label="15% reference level")
    ax.set_title("Reserve Margin Over Time")
    ax.set_xlabel("Time")
    ax.set_ylabel("Reserve Margin (%)")
    ax.legend()
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_contingency_comparison(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(df["modules"], df["largest_smr_contingency_mw"], color="#5B4BB7")
    ax.set_title("Largest SMR Contingency by Module Case")
    ax.set_xlabel("Number of Modules")
    ax.set_ylabel("Largest Single SMR Module Loss (MW)")
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_fossil_by_technology(df: pd.DataFrame, value_col: str = "dispatch_mwh", output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    labels = df["technology"] if "technology" in df.columns else df["fuel_type"]
    ax.bar(labels, df[value_col], color="#C75B12")
    ax.set_title(f"{prettify_label(value_col)} by Technology")
    ax.set_ylabel(prettify_label(value_col))
    ax.tick_params(axis="x", rotation=20)
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_flexible_demand_utilisation(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.plot(df["timestamp"], df["flexible_demand_mw"], color="#6A1B9A")
    ax.set_title("Flexible Demand Utilisation Over Time")
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (MW)")
    ax.grid(True, alpha=0.25)
    return _finalise_figure(fig, output_path)


def plot_scenario_scores(df: pd.DataFrame, output_path: Path | str | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.bar(df["scenario"], df["weighted_total_score"], color="#1F5A85")
    ax.set_title("Weighted Scenario Score")
    ax.set_xlabel("Scenario")
    ax.set_ylabel("Score (0 to 100)")
    ax.grid(True, axis="y", alpha=0.25)
    return _finalise_figure(fig, output_path)

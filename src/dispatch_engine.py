"""Scenario dispatch engine for annual Cyprus SMR assessment."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pandas as pd

from .baseline_analysis import add_energy_columns, add_residual_load
from .battery_model import BatteryConfig, dispatch_battery
from .data_validation import detect_time_resolution
from .fossil_model import allocate_fossil_by_merit_order, calculate_average_fossil
from .smr_model import SMRConfig


def _prepare(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    result = df.copy().sort_values("timestamp").reset_index(drop=True)
    result = add_residual_load(result)
    dt_hours = detect_time_resolution(result).dt_hours
    return result, dt_hours


def run_s0_real_baseline(df: pd.DataFrame) -> pd.DataFrame:
    """Use measured annual values with no simulated SMR."""
    result, _ = _prepare(df)
    result["scenario"] = "S0 Real Baseline"
    result["smr_mw"] = 0.0
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    if "conventional_mw" in result.columns:
        result["fossil_needed_mw"] = result["conventional_mw"].fillna(0)
        result["baseline_label"] = "Measured conventional generation"
    else:
        result["fossil_needed_mw"] = result["residual_load_mw"].clip(lower=0)
        result["baseline_label"] = "Calculated residual fossil equivalent"
    result["curtailment_mw"] = 0.0
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] - result["load_mw"]
    return result


def run_s1_res_fossil(df: pd.DataFrame) -> pd.DataFrame:
    """Simulated RES plus fossil reference dispatch."""
    result, _ = _prepare(df)
    result["scenario"] = "S1 RES + Fossil Reference"
    result["smr_mw"] = 0.0
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def run_s2_baseload_smr(df: pd.DataFrame, smr_config: SMRConfig) -> pd.DataFrame:
    """Run fixed-output baseload SMR scenario."""
    result, _ = _prepare(df)
    result["scenario"] = "S2 Baseload SMR"
    result["smr_mw"] = smr_config.dispatch_baseload(len(result))
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def run_s3_load_following_smr(df: pd.DataFrame, smr_config: SMRConfig) -> pd.DataFrame:
    """Run load-following SMR dispatch with ramp and minimum-output constraints."""
    result, dt_hours = _prepare(df)
    result["scenario"] = "S3 Load-Following SMR"
    result["net_load_mw"] = result["residual_load_mw"]
    result["desired_smr_mw"] = result["net_load_mw"].clip(lower=smr_config.min_output_mw(), upper=smr_config.max_capacity_mw())
    result["smr_mw"] = smr_config.dispatch_load_following(result["net_load_mw"], dt_hours)
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def run_s4_load_following_smr_bess(df: pd.DataFrame, smr_config: SMRConfig, battery_config: BatteryConfig) -> pd.DataFrame:
    """Run load-following SMR with battery support."""
    result, dt_hours = _prepare(df)
    result["scenario"] = "S4 Load-Following SMR + Battery"
    result["net_load_mw"] = result["residual_load_mw"]
    result["smr_mw"] = smr_config.dispatch_load_following(result["net_load_mw"], dt_hours)
    pre_battery_balance = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    battery_df = dispatch_battery(pre_battery_balance, battery_config, dt_hours)
    result = pd.concat([result, battery_df], axis=1)
    result["balance_mw"] = pre_battery_balance + result["battery_discharge_mw"] - result["battery_charge_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def _apply_fossil_model(
    result_df: pd.DataFrame,
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None,
    dt_hours: float,
) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    if fossil_mode == "technology-specific" and tech_table is not None:
        dispatch_df, summary_df = allocate_fossil_by_merit_order(result_df["fossil_needed_mw"], tech_table, dt_hours)
        enriched = result_df.merge(dispatch_df.reset_index(), on="timestamp", how="left")
        fuel_columns = [col for col in enriched.columns if col.endswith("_fuel_mwh")]
        co2_columns = [col for col in enriched.columns if col.endswith("_co2_tonnes")]
        fuel_mass_columns = [col for col in enriched.columns if col.endswith("_fuel_tonnes")]
        enriched["fuel_energy_mwh"] = enriched[fuel_columns].sum(axis=1) if fuel_columns else 0.0
        enriched["co2_tonnes"] = enriched[co2_columns].sum(axis=1) if co2_columns else 0.0
        enriched["fuel_mass_tonnes"] = enriched[fuel_mass_columns].sum(axis=1, min_count=1) if fuel_mass_columns else 0.0
        return enriched, summary_df
    fossil_df = calculate_average_fossil(
        result_df["fossil_needed_mw"],
        dt_hours,
        efficiency=float(fossil_assumptions["average_efficiency"]),
        ef=float(fossil_assumptions["emission_factor_kgco2_per_mwh_fuel"]),
        lhv_mj_per_kg=fossil_assumptions.get("lhv_mj_per_kg"),
    )
    return pd.concat([result_df, fossil_df], axis=1), None


def calculate_dispatch_kpis(result_df: pd.DataFrame, reference_df: pd.DataFrame | None = None) -> dict[str, float | str]:
    """Calculate scenario KPIs required for the thesis analysis."""
    temp = add_energy_columns(result_df)
    total_load_mwh = float(temp["load_mwh"].sum())
    total_pv_mwh = float(temp.get("pv_mwh", pd.Series(dtype=float)).sum())
    total_wind_mwh = float(temp.get("wind_mwh", pd.Series(dtype=float)).sum())
    total_res_mwh = total_pv_mwh + total_wind_mwh
    total_smr_mwh = float(temp.get("smr_mwh", pd.Series(dtype=float)).sum())
    total_fossil_mwh = float(temp.get("fossil_needed_mwh", pd.Series(dtype=float)).sum())
    total_curtailment_mwh = float(temp.get("curtailment_mwh", pd.Series(dtype=float)).sum())
    total_battery_charge_mwh = float(temp.get("battery_charge_mwh", pd.Series(dtype=float)).sum())
    total_battery_discharge_mwh = float(temp.get("battery_discharge_mwh", pd.Series(dtype=float)).sum())
    total_fuel_energy_mwh = float(temp.get("fuel_energy_mwh", pd.Series(dtype=float)).sum())
    total_fuel_mass_tonnes = float(temp.get("fuel_mass_tonnes", pd.Series(dtype=float)).fillna(0).sum())
    if total_fuel_mass_tonnes == 0.0:
        tech_fuel_tonnes = [col for col in temp.columns if col.endswith("_fuel_tonnes")]
        total_fuel_mass_tonnes = float(temp[tech_fuel_tonnes].fillna(0).sum().sum()) if tech_fuel_tonnes else 0.0
    total_co2_tonnes = float(temp.get("co2_tonnes", pd.Series(dtype=float)).sum())

    max_soc = float(temp["battery_soc_mwh"].max()) if "battery_soc_mwh" in temp.columns else 0.0
    kpis: dict[str, float | str] = {
        "scenario": str(temp["scenario"].iloc[0]),
        "total_load_mwh": total_load_mwh,
        "total_pv_mwh": total_pv_mwh,
        "total_wind_mwh": total_wind_mwh,
        "total_res_mwh": total_res_mwh,
        "total_smr_mwh": total_smr_mwh,
        "total_fossil_mwh": total_fossil_mwh,
        "total_curtailment_mwh": total_curtailment_mwh,
        "curtailment_percent_of_available_res": 100 * total_curtailment_mwh / total_res_mwh if total_res_mwh else 0.0,
        "total_battery_charge_mwh": total_battery_charge_mwh,
        "total_battery_discharge_mwh": total_battery_discharge_mwh,
        "fossil_share_percent": 100 * total_fossil_mwh / total_load_mwh if total_load_mwh else 0.0,
        "smr_share_percent": 100 * total_smr_mwh / total_load_mwh if total_load_mwh else 0.0,
        "res_utilisation_percent": 100 * (total_res_mwh - total_curtailment_mwh) / total_res_mwh if total_res_mwh else 0.0,
        "peak_fossil_needed_mw": float(temp["fossil_needed_mw"].max()),
        "peak_residual_load_mw": float(temp["residual_load_mw"].max()),
        "minimum_residual_load_mw": float(temp["residual_load_mw"].min()),
        "maximum_curtailment_mw": float(temp["curtailment_mw"].max()),
        "total_fuel_energy_mwh": total_fuel_energy_mwh,
        "total_fuel_mass_tonnes": total_fuel_mass_tonnes,
        "total_co2_tonnes": total_co2_tonnes,
        "equivalent_battery_cycles": total_battery_discharge_mwh / max_soc if max_soc else 0.0,
    }
    if reference_df is not None:
        ref = calculate_dispatch_kpis(reference_df, reference_df=None)
        kpis["fossil_reduction_vs_S1_mwh"] = float(ref["total_fossil_mwh"]) - total_fossil_mwh
        kpis["co2_reduction_vs_S1_tonnes"] = float(ref["total_co2_tonnes"]) - total_co2_tonnes
        kpis["fuel_reduction_vs_S1_tonnes"] = float(ref["total_fuel_mass_tonnes"]) - total_fuel_mass_tonnes
        kpis["curtailment_change_vs_S1_mwh"] = total_curtailment_mwh - float(ref["total_curtailment_mwh"])
    else:
        kpis["fossil_reduction_vs_S1_mwh"] = 0.0
        kpis["co2_reduction_vs_S1_tonnes"] = 0.0
        kpis["fuel_reduction_vs_S1_tonnes"] = 0.0
        kpis["curtailment_change_vs_S1_mwh"] = 0.0
    return kpis


def run_all_scenarios(
    df: pd.DataFrame,
    scenario_names: list[str],
    smr_config: SMRConfig,
    battery_config: BatteryConfig,
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Run requested scenarios and return detailed results plus KPI summary."""
    dt_hours = detect_time_resolution(df).dt_hours
    scenario_functions = {
        "S0": lambda: run_s0_real_baseline(df),
        "S1": lambda: run_s1_res_fossil(df),
        "S2": lambda: run_s2_baseload_smr(df, smr_config),
        "S3": lambda: run_s3_load_following_smr(df, smr_config),
        "S4": lambda: run_s4_load_following_smr_bess(df, smr_config, battery_config),
    }
    results: dict[str, pd.DataFrame] = {}
    summaries: list[dict[str, Any]] = []
    reference_s1: pd.DataFrame | None = None

    for scenario_key in scenario_names:
        result = scenario_functions[scenario_key]()
        result, fossil_summary = _apply_fossil_model(result, fossil_mode, fossil_assumptions, tech_table, dt_hours)
        result.attrs["smr_config"] = asdict(smr_config)
        result.attrs["battery_config"] = asdict(battery_config)
        if scenario_key == "S1":
            reference_s1 = result.copy()
        results[scenario_key] = result
        summary = calculate_dispatch_kpis(result, reference_df=reference_s1 if scenario_key != "S1" else result)
        if fossil_summary is not None:
            summary["unmet_load_mwh"] = float(result.get("unmet_load_mw", pd.Series(dtype=float)).fillna(0).sum() * dt_hours)
        summaries.append(summary)

    return {"results": results, "summary_df": pd.DataFrame(summaries)}

"""Scenario dispatch engine for annual Cyprus SMR assessment."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pandas as pd

from .availability_model import AvailabilityConfig, apply_smr_availability
from .baseline_analysis import add_energy_columns, add_residual_load
from .battery_model import BatteryConfig, dispatch_battery
from .cost_model import CostConfig, calculate_costs
from .data_validation import detect_time_resolution
from .flexible_demand import FlexibleDemandConfig, dispatch_flexible_demand
from .fossil_model import allocate_fossil_by_merit_order, calculate_average_fossil
from .grid_support import calculate_synchronous_support
from .ramping_analysis import calculate_ramping_kpis
from .reserve_margin import calculate_reserve_margin
from .scoring_model import ScoreWeights, calculate_scenario_scores
from .smr_model import SMRConfig


def _prepare(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    result = df.copy().sort_values("timestamp").reset_index(drop=True)
    result = add_residual_load(result)
    dt_hours = detect_time_resolution(result).dt_hours
    return result, dt_hours


def _initialise_common(result: pd.DataFrame, scenario_name: str) -> pd.DataFrame:
    result["scenario"] = scenario_name
    result["battery_power_mw"] = 0.0
    result["flexible_demand_mw"] = 0.0
    result["flexible_demand_mwh"] = 0.0
    result["desalinated_water_m3"] = 0.0
    result["hydrogen_kg"] = 0.0
    return result


def _assign_operational_frame(result: pd.DataFrame, extra_df: pd.DataFrame) -> pd.DataFrame:
    """Assign operational columns without creating duplicate column names.

    Several scenario pathways initialise battery or flexible-demand columns and
    then compute detailed dispatch traces later. Using ``concat`` would create
    duplicated column names, which in turn breaks downstream Series-based
    calculations such as reserve margin estimation. This helper overwrites the
    pre-initialised placeholders with the computed values in a predictable way.
    """
    for column in extra_df.columns:
        result[column] = extra_df[column].to_numpy()
    return result


def run_s0_real_baseline(df: pd.DataFrame) -> pd.DataFrame:
    result, _ = _prepare(df)
    result = _initialise_common(result, "S0 Real Baseline")
    result["smr_mw"] = 0.0
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    result["available_smr_modules"] = 0.0
    result["available_smr_capacity_mw"] = 0.0
    result["smr_outage_flag"] = 0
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
    result, _ = _prepare(df)
    result = _initialise_common(result, "S1 RES + Fossil Reference")
    result["smr_mw"] = 0.0
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    result["available_smr_modules"] = 0.0
    result["available_smr_capacity_mw"] = 0.0
    result["smr_outage_flag"] = 0
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def _dispatch_with_smr(
    df: pd.DataFrame,
    scenario_name: str,
    smr_config: SMRConfig,
    availability_config: AvailabilityConfig,
    dt_hours: float,
    *,
    baseload: bool,
) -> pd.DataFrame:
    result, _ = _prepare(df)
    result = apply_smr_availability(result, smr_config, availability_config)
    result = _initialise_common(result, scenario_name)
    available_capacity = result["available_smr_capacity_mw"]
    if baseload:
        result["smr_mw"] = smr_config.dispatch_baseload(len(result), available_capacity_series=available_capacity)
    else:
        result["net_load_mw"] = result["residual_load_mw"]
        result["smr_mw"] = smr_config.dispatch_load_following(result["net_load_mw"], dt_hours, available_capacity_series=available_capacity)
    result["smr_ramp_limit_mw"] = smr_config.ramp_limit_mw(dt_hours)
    result["battery_charge_mw"] = 0.0
    result["battery_discharge_mw"] = 0.0
    result["battery_soc_mwh"] = 0.0
    result["battery_soc_fraction"] = 0.0
    return result


def _apply_flexible_then_battery(
    base_balance: pd.Series,
    dt_hours: float,
    battery_config: BatteryConfig | None,
    flexible_config: FlexibleDemandConfig | None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    flexible_config = flexible_config or FlexibleDemandConfig(enabled=False)
    battery_config = battery_config or BatteryConfig(power_mw=0.0, energy_mwh=0.0)
    if flexible_config.enabled and flexible_config.priority == "before_battery":
        flexible_df = dispatch_flexible_demand(base_balance, flexible_config, dt_hours)
        balance_after_flexible = base_balance - flexible_df["flexible_demand_mw"]
        battery_df = dispatch_battery(balance_after_flexible, battery_config, dt_hours)
        final_balance = balance_after_flexible + battery_df["battery_discharge_mw"] - battery_df["battery_charge_mw"]
    else:
        battery_df = dispatch_battery(base_balance, battery_config, dt_hours)
        balance_after_battery = base_balance + battery_df["battery_discharge_mw"] - battery_df["battery_charge_mw"]
        flexible_df = dispatch_flexible_demand(balance_after_battery, flexible_config, dt_hours)
        final_balance = balance_after_battery - flexible_df["flexible_demand_mw"]
    return battery_df, flexible_df, final_balance


def run_s2_baseload_smr(df: pd.DataFrame, smr_config: SMRConfig, availability_config: AvailabilityConfig) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _dispatch_with_smr(result, "S2 Baseload SMR", smr_config, availability_config, dt_hours, baseload=True)
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def run_s3_load_following_smr(df: pd.DataFrame, smr_config: SMRConfig, availability_config: AvailabilityConfig) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _dispatch_with_smr(result, "S3 Load-Following SMR", smr_config, availability_config, dt_hours, baseload=False)
    result["balance_mw"] = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    result["curtailment_mw"] = result["balance_mw"].clip(lower=0)
    result["fossil_needed_mw"] = (-result["balance_mw"]).clip(lower=0)
    return result


def run_s4_load_following_smr_bess(
    df: pd.DataFrame,
    smr_config: SMRConfig,
    battery_config: BatteryConfig,
    availability_config: AvailabilityConfig,
) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _dispatch_with_smr(result, "S4 Load-Following SMR + Battery", smr_config, availability_config, dt_hours, baseload=False)
    result["battery_power_mw"] = battery_config.power_mw
    pre_balance = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    battery_df, flexible_df, final_balance = _apply_flexible_then_battery(pre_balance, dt_hours, battery_config, FlexibleDemandConfig(enabled=False))
    result = _assign_operational_frame(result, battery_df)
    result = _assign_operational_frame(result, flexible_df)
    result["balance_mw"] = final_balance
    result["curtailment_mw"] = final_balance.clip(lower=0)
    result["fossil_needed_mw"] = (-final_balance).clip(lower=0)
    return result


def run_s6_battery_only(df: pd.DataFrame, battery_config: BatteryConfig) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _initialise_common(result, "S6 Battery-Only Flexibility Case")
    result["smr_mw"] = 0.0
    result["available_smr_modules"] = 0.0
    result["available_smr_capacity_mw"] = 0.0
    result["smr_outage_flag"] = 0
    result["smr_ramp_limit_mw"] = 0.0
    result["battery_power_mw"] = battery_config.power_mw
    pre_balance = result["pv_mw"] + result["wind_mw"] - result["load_mw"]
    battery_df, flexible_df, final_balance = _apply_flexible_then_battery(pre_balance, dt_hours, battery_config, FlexibleDemandConfig(enabled=False))
    result = _assign_operational_frame(result, battery_df)
    result = _assign_operational_frame(result, flexible_df)
    result["balance_mw"] = final_balance
    result["curtailment_mw"] = final_balance.clip(lower=0)
    result["fossil_needed_mw"] = (-final_balance).clip(lower=0)
    return result


def run_s7_load_following_smr_flexible(
    df: pd.DataFrame,
    smr_config: SMRConfig,
    availability_config: AvailabilityConfig,
    flexible_config: FlexibleDemandConfig,
) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _dispatch_with_smr(result, "S7 Load-Following SMR + Flexible Demand", smr_config, availability_config, dt_hours, baseload=False)
    pre_balance = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    battery_df, flexible_df, final_balance = _apply_flexible_then_battery(
        pre_balance,
        dt_hours,
        BatteryConfig(power_mw=0.0, energy_mwh=0.0, round_trip_efficiency=1.0, initial_soc_fraction=0.0, min_soc_fraction=0.0, max_soc_fraction=1.0),
        flexible_config,
    )
    result = _assign_operational_frame(result, battery_df)
    result = _assign_operational_frame(result, flexible_df)
    result["balance_mw"] = final_balance
    result["curtailment_mw"] = final_balance.clip(lower=0)
    result["fossil_needed_mw"] = (-final_balance).clip(lower=0)
    return result


def run_s8_load_following_smr_battery_flexible(
    df: pd.DataFrame,
    smr_config: SMRConfig,
    battery_config: BatteryConfig,
    availability_config: AvailabilityConfig,
    flexible_config: FlexibleDemandConfig,
) -> pd.DataFrame:
    result, dt_hours = _prepare(df)
    result = _dispatch_with_smr(result, "S8 Load-Following SMR + Battery + Flexible Demand", smr_config, availability_config, dt_hours, baseload=False)
    result["battery_power_mw"] = battery_config.power_mw
    pre_balance = result["pv_mw"] + result["wind_mw"] + result["smr_mw"] - result["load_mw"]
    battery_df, flexible_df, final_balance = _apply_flexible_then_battery(pre_balance, dt_hours, battery_config, flexible_config)
    result = _assign_operational_frame(result, battery_df)
    result = _assign_operational_frame(result, flexible_df)
    result["balance_mw"] = final_balance
    result["curtailment_mw"] = final_balance.clip(lower=0)
    result["fossil_needed_mw"] = (-final_balance).clip(lower=0)
    return result


def _apply_fossil_model(
    result_df: pd.DataFrame,
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None,
    dt_hours: float,
) -> tuple[pd.DataFrame, pd.DataFrame | None, pd.DataFrame | None]:
    if fossil_mode in {"technology-specific", "cyprus-fleet"} and tech_table is not None:
        dispatch_df, tech_summary_df, station_summary_df = allocate_fossil_by_merit_order(result_df["fossil_needed_mw"], tech_table, dt_hours)
        dispatch_frame = dispatch_df.copy().reset_index(drop=True)
        dispatch_frame["timestamp"] = pd.to_datetime(result_df["timestamp"]).to_numpy()
        enriched = result_df.merge(dispatch_frame, on="timestamp", how="left")
        fuel_columns = [col for col in enriched.columns if col.endswith("_fuel_mwh")]
        co2_columns = [col for col in enriched.columns if col.endswith("_co2_tonnes")]
        fuel_mass_columns = [col for col in enriched.columns if col.endswith("_fuel_tonnes")]
        enriched["fuel_energy_mwh"] = enriched[fuel_columns].sum(axis=1) if fuel_columns else 0.0
        enriched["co2_tonnes"] = enriched[co2_columns].sum(axis=1) if co2_columns else 0.0
        enriched["fuel_mass_tonnes"] = enriched[fuel_mass_columns].sum(axis=1, min_count=1) if fuel_mass_columns else 0.0
        return enriched, tech_summary_df, station_summary_df
    fossil_df = calculate_average_fossil(
        result_df["fossil_needed_mw"],
        dt_hours,
        efficiency=float(fossil_assumptions["average_efficiency"]),
        ef=float(fossil_assumptions["emission_factor_kgco2_per_mwh_fuel"]),
        lhv_mj_per_kg=fossil_assumptions.get("lhv_mj_per_kg"),
    )
    return pd.concat([result_df, fossil_df], axis=1), None, None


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
    total_flexible_mwh = float(temp.get("flexible_demand_mwh", pd.Series(dtype=float)).sum())
    total_fuel_energy_mwh = float(temp.get("fuel_energy_mwh", pd.Series(dtype=float)).sum())
    total_fuel_mass_tonnes = float(temp.get("fuel_mass_tonnes", pd.Series(dtype=float)).fillna(0).sum())
    if total_fuel_mass_tonnes == 0.0:
        tech_fuel_tonnes = [col for col in temp.columns if col.endswith("_fuel_tonnes")]
        total_fuel_mass_tonnes = float(temp[tech_fuel_tonnes].fillna(0).sum().sum()) if tech_fuel_tonnes else 0.0
    total_co2_tonnes = float(temp.get("co2_tonnes", pd.Series(dtype=float)).sum())
    max_soc = float(temp["battery_soc_mwh"].max()) if "battery_soc_mwh" in temp.columns else 0.0
    if "available_smr_capacity_mw" in temp.columns:
        max_possible_smr_mwh = float((temp["available_smr_capacity_mw"].fillna(0) * temp["dt_hours_actual"]).sum())
    else:
        max_possible_smr_mwh = total_smr_mwh
    time_at_min = float((temp.get("smr_mw", pd.Series(dtype=float)) <= (temp.get("available_smr_capacity_mw", pd.Series(dtype=float)).fillna(0) * 0.30 + 1e-9)).mean() * 100) if "smr_mw" in temp.columns else 0.0
    time_at_max = float((temp.get("smr_mw", pd.Series(dtype=float)) >= temp.get("available_smr_capacity_mw", pd.Series(dtype=float)).fillna(0) - 1e-9).mean() * 100) if "smr_mw" in temp.columns else 0.0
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
        "total_flexible_demand_mwh": total_flexible_mwh,
        "desalinated_water_m3": float(temp.get("desalinated_water_m3", pd.Series(dtype=float)).sum()),
        "hydrogen_kg": float(temp.get("hydrogen_kg", pd.Series(dtype=float)).sum()),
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
        "smr_utilisation_percent": 100 * total_smr_mwh / max_possible_smr_mwh if max_possible_smr_mwh else 0.0,
        "smr_full_load_hours": total_smr_mwh / float(temp.get("available_smr_capacity_mw", pd.Series([0])).max()) if "available_smr_capacity_mw" in temp.columns and float(temp["available_smr_capacity_mw"].max()) > 0 else 0.0,
        "smr_average_output_mw": float(temp.get("smr_mw", pd.Series(dtype=float)).mean()) if "smr_mw" in temp.columns else 0.0,
        "smr_time_at_minimum_percent": time_at_min,
        "smr_time_at_maximum_percent": time_at_max,
        "measured_curtailment_mwh": float(temp.get("measured_curtailment_mwh", pd.Series(dtype=float)).sum()),
    }
    if reference_df is not None:
        ref = calculate_dispatch_kpis(reference_df, reference_df=None)
        kpis["fossil_reduction_vs_S1_mwh"] = float(ref["total_fossil_mwh"]) - total_fossil_mwh
        kpis["co2_reduction_vs_S1_tonnes"] = float(ref["total_co2_tonnes"]) - total_co2_tonnes
        kpis["fuel_reduction_vs_S1_tonnes"] = float(ref["total_fuel_mass_tonnes"]) - total_fuel_mass_tonnes
        kpis["curtailment_change_vs_S1_mwh"] = total_curtailment_mwh - float(ref["total_curtailment_mwh"])
        kpis["curtailment_reduction_due_to_flexible_demand_mwh"] = float(ref["total_curtailment_mwh"]) - total_curtailment_mwh
        kpis["simulated_vs_measured_curtailment_difference_mwh"] = total_curtailment_mwh - kpis["measured_curtailment_mwh"]
    else:
        kpis["fossil_reduction_vs_S1_mwh"] = 0.0
        kpis["co2_reduction_vs_S1_tonnes"] = 0.0
        kpis["fuel_reduction_vs_S1_tonnes"] = 0.0
        kpis["curtailment_change_vs_S1_mwh"] = 0.0
        kpis["curtailment_reduction_due_to_flexible_demand_mwh"] = 0.0
        kpis["simulated_vs_measured_curtailment_difference_mwh"] = total_curtailment_mwh - kpis["measured_curtailment_mwh"]
    return kpis


def run_all_scenarios(
    df: pd.DataFrame,
    scenario_names: list[str],
    smr_config: SMRConfig,
    battery_config: BatteryConfig,
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None = None,
    *,
    availability_config: AvailabilityConfig | None = None,
    flexible_config: FlexibleDemandConfig | None = None,
    reserve_options: dict[str, Any] | None = None,
    grid_support_options: dict[str, Any] | None = None,
    cost_config: CostConfig | None = None,
    score_weights: ScoreWeights | None = None,
) -> dict[str, Any]:
    """Run requested scenarios and return detailed results plus KPI summary."""
    availability_config = availability_config or AvailabilityConfig(mode="none")
    flexible_config = flexible_config or FlexibleDemandConfig(enabled=False)
    reserve_options = reserve_options or {}
    grid_support_options = grid_support_options or {}
    cost_config = cost_config or CostConfig(enabled=False)
    score_weights = score_weights or ScoreWeights()
    dt_hours = detect_time_resolution(df).dt_hours
    scenario_functions = {
        "S0": lambda: run_s0_real_baseline(df),
        "S1": lambda: run_s1_res_fossil(df),
        "S2": lambda: run_s2_baseload_smr(df, smr_config, availability_config),
        "S3": lambda: run_s3_load_following_smr(df, smr_config, availability_config),
        "S4": lambda: run_s4_load_following_smr_bess(df, smr_config, battery_config, availability_config),
        "S6": lambda: run_s6_battery_only(df, battery_config),
        "S7": lambda: run_s7_load_following_smr_flexible(df, smr_config, availability_config, flexible_config),
        "S8": lambda: run_s8_load_following_smr_battery_flexible(df, smr_config, battery_config, availability_config, flexible_config),
    }
    results: dict[str, pd.DataFrame] = {}
    summaries: list[dict[str, Any]] = []
    reference_s1: pd.DataFrame | None = None
    fossil_technology: dict[str, pd.DataFrame] = {}
    fossil_station: dict[str, pd.DataFrame] = {}
    reserve_results: dict[str, dict[str, Any]] = {}
    ramp_results: dict[str, dict[str, Any]] = {}
    grid_support_results: dict[str, dict[str, Any]] = {}

    for scenario_key in scenario_names:
        result = scenario_functions[scenario_key]()
        result, tech_summary, station_summary = _apply_fossil_model(result, fossil_mode, fossil_assumptions, tech_table, dt_hours)
        reserve_df, reserve_summary = calculate_reserve_margin(
            result,
            include_battery=reserve_options.get("include_battery", True),
            include_res=reserve_options.get("include_res", False),
            conventional_available_mw=reserve_options.get("conventional_available_mw"),
            include_smr=reserve_options.get("include_smr", True),
        )
        result["reserve_margin_percent"] = reserve_df["reserve_margin_percent"]
        support_df, support_summary = calculate_synchronous_support(
            result,
            battery_enabled=float(battery_config.energy_mwh) > 0,
            battery_power_mw=float(battery_config.power_mw),
            battery_inverter_mode=str(grid_support_options.get("battery_inverter_mode", "energy_only")),
            grid_support_reserve_fraction=float(grid_support_options.get("grid_support_reserve_fraction", 0.20)),
            grid_forming_support_fraction=float(grid_support_options.get("grid_forming_support_fraction", 0.50)),
            black_start_capable=bool(grid_support_options.get("black_start_capable", False)),
            synthetic_inertia_enabled=bool(grid_support_options.get("synthetic_inertia_enabled", False)),
            support_share_threshold_percent=float(reserve_options.get("synchronous_support_threshold_percent", 25.0)),
        )
        result["bess_synchronous_equivalent_mw"] = support_df["bess_synchronous_equivalent_mw"]
        result["synchronous_support_mw"] = support_df["synchronous_support_mw"]
        result["synchronous_support_share_percent"] = support_df["synchronous_support_share_percent"]
        ramp_summary = calculate_ramping_kpis(result, dt_hours)
        result.attrs["smr_config"] = asdict(smr_config)
        result.attrs["battery_config"] = asdict(battery_config)
        if availability_config is not None:
            result.attrs["availability_config"] = asdict(availability_config)
        if flexible_config is not None:
            result.attrs["flexible_config"] = asdict(flexible_config)
        if scenario_key == "S1":
            reference_s1 = result.copy()
        results[scenario_key] = result
        summary = calculate_dispatch_kpis(result, reference_df=reference_s1 if scenario_key != "S1" else result)
        summary.update(reserve_summary)
        summary.update(support_summary)
        summary.update(ramp_summary)
        if tech_summary is not None:
            fossil_technology[scenario_key] = tech_summary
            fossil_station[scenario_key] = station_summary if station_summary is not None else pd.DataFrame()
            summary["unmet_load_mwh"] = float(result.get("unmet_load_mw", pd.Series(dtype=float)).fillna(0).sum() * dt_hours)
        reserve_results[scenario_key] = reserve_summary
        ramp_results[scenario_key] = ramp_summary
        grid_support_results[scenario_key] = support_summary
        summaries.append(summary)

    summary_df = pd.DataFrame(summaries)
    summary_df = calculate_costs(summary_df, cost_config)
    score_df = calculate_scenario_scores(summary_df, score_weights)
    score_columns = [col for col in score_df.columns if col.startswith("score_") or col == "weighted_total_score"]
    if score_columns:
        summary_df = summary_df.merge(score_df[["scenario", *score_columns]], on="scenario", how="left")
    if "fossil_ramp_requirement_mw" in summary_df.columns:
        s1_rows = summary_df[summary_df["scenario"].astype(str).str.contains("S1")]
        if not s1_rows.empty:
            s1_ramp = float(s1_rows.iloc[0]["fossil_ramp_requirement_mw"])
            summary_df["fossil_ramp_reduction_vs_S1_mw"] = s1_ramp - summary_df["fossil_ramp_requirement_mw"]
        else:
            summary_df["fossil_ramp_reduction_vs_S1_mw"] = 0.0
    return {
        "results": results,
        "summary_df": summary_df,
        "score_df": score_df,
        "fossil_by_technology": fossil_technology,
        "fossil_by_station": fossil_station,
        "reserve_results": reserve_results,
        "ramping_results": ramp_results,
        "grid_support_results": grid_support_results,
    }

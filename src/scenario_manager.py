"""Scenario preset execution, stress-test controls, and sensitivity execution."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from itertools import product
from typing import Any

import pandas as pd

from .availability_model import AvailabilityConfig
from .battery_model import BatteryConfig
from .config import load_default_assumptions
from .cost_model import CostConfig
from .curtailment_analysis import reconstruct_available_res_timeseries
from .dispatch_engine import run_all_scenarios
from .flexible_demand import FlexibleDemandConfig
from .scenario_presets import apply_preset_to_config, get_preset
from .scoring_model import ScoreWeights
from .smr_model import SMRConfig


INTERNAL_SCENARIO_MAP = {
    "real_baseline": "S0",
    "res_fossil_reference": "S1",
    "battery_only": "S6",
    "smr_baseload": "S2",
    "smr_load_following": "S3",
    "smr_load_following_battery": "S4",
    "smr_load_following_flexible_demand": "S7",
    "smr_load_following_battery_flexible_demand": "S8",
}


def apply_multipliers(df: pd.DataFrame, load_mult: float, pv_mult: float, wind_mult: float) -> pd.DataFrame:
    """Apply load, PV, and wind stress-test multipliers."""
    result = df.copy()
    result["load_mw"] = result["load_mw"] * load_mult
    result["pv_mw"] = result["pv_mw"] * pv_mult
    result["wind_mw"] = result["wind_mw"] * wind_mult
    stress = (load_mult, pv_mult, wind_mult) != (1.0, 1.0, 1.0)
    result["stress_test_applied"] = stress
    result["stress_test_label"] = (
        "Simulated future RES stress-test, not measured historical operation. "
        f"load x{load_mult:.2f}, pv x{pv_mult:.2f}, wind x{wind_mult:.2f}"
    )
    return result


def _build_configs_from_assumptions(
    assumptions: dict[str, Any],
) -> tuple[SMRConfig, BatteryConfig, dict[str, Any], AvailabilityConfig, FlexibleDemandConfig, dict[str, Any], CostConfig, ScoreWeights]:
    smr = SMRConfig(
        module_mw=float(assumptions["smr"]["module_mw"]),
        modules=int(assumptions["smr"]["default_modules"]),
        min_output_fraction=float(assumptions["smr"]["min_output_fraction"]),
        ramp_rate_fraction_per_hour=float(assumptions["smr"]["ramp_rate_fraction_per_hour"]),
        allow_module_shutdown=bool(assumptions["smr"].get("allow_module_shutdown", False)),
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
        enabled=bool(assumptions["flexible_demand"].get("enabled", False)),
        demand_type=str(assumptions["flexible_demand"].get("demand_type", "generic")),
        capacity_mw=float(assumptions["flexible_demand"].get("capacity_mw", 0.0)),
        minimum_operating_power_mw=float(assumptions["flexible_demand"].get("minimum_operating_power_mw", 0.0)),
        priority=str(assumptions["flexible_demand"].get("priority", "after_battery")),
        desalination_kwh_per_m3=float(assumptions["flexible_demand"].get("desalination_kwh_per_m3", 4.0)),
        electrolysis_kwh_per_kg_h2=float(assumptions["flexible_demand"].get("electrolysis_kwh_per_kg_h2", 52.0)),
    )
    reserve = dict(assumptions.get("reserve", {}))
    cost = CostConfig(**assumptions.get("cost", {}))
    scoring = ScoreWeights(**assumptions.get("scoring", {}))
    fossil = dict(assumptions.get("fossil", {}))
    return smr, battery, fossil, availability, flexible, reserve, cost, scoring


def _resolve_internal_scenarios(preset: dict[str, Any]) -> list[str]:
    if preset["operation_mode"] == "custom":
        if preset.get("smr_enabled") and preset.get("battery_enabled") and preset.get("flexible_demand_enabled"):
            target = "S8"
        elif preset.get("smr_enabled") and preset.get("flexible_demand_enabled"):
            target = "S7"
        elif preset.get("smr_enabled") and preset.get("battery_enabled"):
            target = "S4"
        elif preset.get("smr_enabled") and str(preset.get("smr_operation_mode", "")).lower() == "baseload":
            target = "S2"
        elif preset.get("smr_enabled"):
            target = "S3"
        elif preset.get("battery_enabled"):
            target = "S6"
        else:
            target = "S1"
    else:
        target = INTERNAL_SCENARIO_MAP[preset["operation_mode"]]
    if target in {"S0", "S1"}:
        return [target]
    return ["S1", target]


def _scenario_metadata_row(
    preset: dict[str, Any],
    assumptions: dict[str, Any],
    *,
    timestamp_run: str,
) -> dict[str, Any]:
    return {
        "scenario_key": preset["key"],
        "scenario_id": preset["id"],
        "scenario_name": preset["display_name"],
        "scenario_short_name": preset["short_name"],
        "scenario_category": preset["category_display_name"],
        "measured_or_simulated": preset["measured_or_simulated"],
        "confidence_level": preset["confidence_level"],
        "pv_case_label": preset["pv_case_label"],
        "res_input_basis": preset["res_input_basis"],
        "pv_multiplier": preset["pv_multiplier"],
        "wind_multiplier": preset["wind_multiplier"],
        "load_multiplier": preset["load_multiplier"],
        "smr_enabled": preset["smr_enabled"],
        "smr_modules": preset["smr_modules"],
        "smr_capacity_mw": preset["smr_capacity_mw"],
        "smr_operation_mode": preset["smr_operation_mode"],
        "smr_min_output_fraction": preset["smr_min_output_fraction"],
        "smr_ramp_rate_fraction_per_hour": preset["smr_ramp_rate_fraction_per_hour"],
        "smr_availability_mode": preset["smr_availability_mode"],
        "smr_availability_factor": preset["smr_availability_factor"],
        "battery_enabled": preset["battery_enabled"],
        "battery_power_mw": preset["battery_power_mw"],
        "battery_energy_mwh": preset["battery_energy_mwh"],
        "battery_inverter_mode": preset["battery_inverter_mode"],
        "flexible_demand_enabled": preset["flexible_demand_enabled"],
        "flexible_demand_type": preset["flexible_demand_type"],
        "flexible_demand_capacity_mw": preset["flexible_demand_capacity_mw"],
        "fossil_model_mode": preset["fossil_model_mode"],
        "cost_context_enabled": preset["cost_context_enabled"],
        "assumption_lock_state": preset["assumption_lock_state"],
        "notes": preset.get("notes", ""),
        "timestamp_run": timestamp_run,
        "assumptions_used": assumptions,
    }


def run_scenario_preset(
    df: pd.DataFrame,
    preset: dict[str, Any],
    global_options: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run one scenario preset and return the detailed dataframe plus its summary."""
    options = global_options or {}
    base_assumptions = options.get("base_assumptions") or load_default_assumptions()
    assumptions = apply_preset_to_config(preset, base_assumptions)
    tech_table = options.get("tech_table")
    if tech_table is None:
        raise ValueError("Technology assumptions table is required to run scenario presets.")
    input_df = df.copy().reset_index(drop=True)
    res_input_basis = str(preset.get("res_input_basis", assumptions.get("simulation", {}).get("res_input_basis", "accepted")))
    curtailment_df = options.get("curtailment_df")
    if res_input_basis == "estimated_available" and curtailment_df is not None and not curtailment_df.empty:
        input_df, reconstruction_warnings = reconstruct_available_res_timeseries(input_df, curtailment_df)
        input_df["pv_mw"] = input_df["pv_available_mw"]
        input_df["wind_mw"] = input_df["wind_accepted_mw"]
    else:
        reconstruction_warnings = []
        if res_input_basis == "estimated_available":
            res_input_basis = "accepted"
            preset["res_input_basis"] = "accepted"
            preset["notes"] = (preset.get("notes", "") + " Estimated available RES was requested but no official curtailment data were loaded, so the run fell back to accepted RES after curtailment.").strip()
    working_df = apply_multipliers(
        input_df,
        load_mult=float(preset["load_multiplier"]),
        pv_mult=float(preset["pv_multiplier"]),
        wind_mult=float(preset["wind_multiplier"]),
    )
    smr, battery, fossil, availability, flexible, reserve, cost, scoring = _build_configs_from_assumptions(assumptions)
    grid_support_options = {
        "battery_inverter_mode": assumptions.get("battery", {}).get("battery_inverter_mode", "energy_only"),
        "grid_support_reserve_fraction": assumptions.get("battery", {}).get("grid_support_reserve_fraction", 0.20),
        "grid_forming_support_fraction": assumptions.get("battery", {}).get("grid_forming_support_fraction", 0.50),
        "black_start_capable": assumptions.get("battery", {}).get("black_start_capable", False),
        "synthetic_inertia_enabled": assumptions.get("battery", {}).get("synthetic_inertia_enabled", False),
    }
    internal_scenarios = _resolve_internal_scenarios(preset)
    run = run_all_scenarios(
        working_df,
        internal_scenarios,
        smr,
        battery,
        str(fossil.get("mode", "average")),
        fossil,
        tech_table,
        availability_config=availability,
        flexible_config=flexible,
        reserve_options=reserve,
        grid_support_options=grid_support_options,
        cost_config=cost,
        score_weights=scoring,
    )
    selected_internal_key = internal_scenarios[-1]
    detailed_result = run["results"][selected_internal_key].copy()
    selected_summary_row = run["summary_df"].iloc[-1].to_dict()
    timestamp_run = datetime.now().isoformat(timespec="seconds")
    metadata = _scenario_metadata_row(preset, assumptions, timestamp_run=timestamp_run)
    selected_summary_row.update(metadata)
    selected_summary_row["reconstruction_warnings"] = " | ".join(reconstruction_warnings) if reconstruction_warnings else ""
    detailed_result.attrs["scenario_preset"] = preset
    detailed_result.attrs["assumptions_used"] = assumptions
    detailed_result.attrs["timestamp_run"] = timestamp_run
    detailed_result.attrs["res_input_basis"] = res_input_basis
    detailed_result.attrs["reconstruction_warnings"] = reconstruction_warnings
    detailed_result.attrs["internal_scenario_key"] = selected_internal_key
    detailed_result.attrs["fossil_by_technology"] = run["fossil_by_technology"].get(selected_internal_key, pd.DataFrame())
    detailed_result.attrs["fossil_by_station"] = run["fossil_by_station"].get(selected_internal_key, pd.DataFrame())
    detailed_result.attrs["reserve_summary"] = run["reserve_results"].get(selected_internal_key, {})
    detailed_result.attrs["ramping_summary"] = run["ramping_results"].get(selected_internal_key, {})
    detailed_result.attrs["grid_support_summary"] = run["grid_support_results"].get(selected_internal_key, {})
    detailed_result.attrs["score_df"] = run["score_df"]
    return detailed_result, selected_summary_row


def run_multiple_scenario_presets(
    df: pd.DataFrame,
    preset_keys: list[str],
    global_options: dict[str, Any] | None = None,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Run several preset scenarios and return detailed outputs plus one summary row per preset."""
    unique_keys = list(dict.fromkeys(preset_keys))
    if not unique_keys:
        raise ValueError("Select at least one scenario preset before running the simulation.")

    results_dict: dict[str, pd.DataFrame] = {}
    summary_rows: list[dict[str, Any]] = []
    fossil_by_technology: dict[str, pd.DataFrame] = {}
    fossil_by_station: dict[str, pd.DataFrame] = {}
    reserve_results: dict[str, dict[str, Any]] = {}
    ramping_results: dict[str, dict[str, Any]] = {}
    grid_support_results: dict[str, dict[str, Any]] = {}
    assumptions_used_rows: list[dict[str, Any]] = []

    for preset_key in unique_keys:
        preset = get_preset(preset_key)
        detailed_result, summary = run_scenario_preset(df, preset, global_options=global_options)
        results_dict[preset_key] = detailed_result
        summary_rows.append(summary)
        fossil_by_technology[preset_key] = detailed_result.attrs.get("fossil_by_technology", pd.DataFrame())
        fossil_by_station[preset_key] = detailed_result.attrs.get("fossil_by_station", pd.DataFrame())
        reserve_results[preset_key] = detailed_result.attrs.get("reserve_summary", {})
        ramping_results[preset_key] = detailed_result.attrs.get("ramping_summary", {})
        grid_support_results[preset_key] = detailed_result.attrs.get("grid_support_summary", {})
        assumptions_used_rows.append(
            {
                "scenario_key": preset_key,
                "scenario_id": summary["scenario_id"],
                "scenario_name": summary["scenario_name"],
                "scenario_category": summary["scenario_category"],
                "measured_or_simulated": summary["measured_or_simulated"],
                "confidence_level": summary["confidence_level"],
                "res_input_basis": summary["res_input_basis"],
                "pv_multiplier": summary["pv_multiplier"],
                "wind_multiplier": summary["wind_multiplier"],
                "load_multiplier": summary["load_multiplier"],
                "smr_modules": summary["smr_modules"],
                "smr_capacity_mw": summary["smr_capacity_mw"],
                "smr_operation_mode": summary["smr_operation_mode"],
                "smr_min_output_fraction": summary["smr_min_output_fraction"],
                "smr_ramp_rate_fraction_per_hour": summary["smr_ramp_rate_fraction_per_hour"],
                "smr_availability_mode": summary["smr_availability_mode"],
                "smr_availability_factor": summary["smr_availability_factor"],
                "battery_enabled": summary["battery_enabled"],
                "battery_power_mw": summary["battery_power_mw"],
                "battery_energy_mwh": summary["battery_energy_mwh"],
                "battery_inverter_mode": summary["battery_inverter_mode"],
                "flexible_demand_enabled": summary["flexible_demand_enabled"],
                "flexible_demand_type": summary["flexible_demand_type"],
                "flexible_demand_capacity_mw": summary["flexible_demand_capacity_mw"],
                "fossil_model_mode": summary["fossil_model_mode"],
                "timestamp_run": summary["timestamp_run"],
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_df.attrs["fossil_by_technology"] = fossil_by_technology
    summary_df.attrs["fossil_by_station"] = fossil_by_station
    summary_df.attrs["reserve_results"] = reserve_results
    summary_df.attrs["ramping_results"] = ramping_results
    summary_df.attrs["grid_support_results"] = grid_support_results
    summary_df.attrs["assumptions_used_df"] = pd.DataFrame(assumptions_used_rows)
    summary_df.attrs["scenario_definitions_df"] = pd.DataFrame(
        [
            {
                "scenario_key": row["scenario_key"],
                "scenario_id": row["scenario_id"],
                "scenario_name": row["scenario_name"],
                "scenario_short_name": row["scenario_short_name"],
                "scenario_category": row["scenario_category"],
                "purpose": row.get("notes", ""),
                "measured_or_simulated": row["measured_or_simulated"],
                "confidence_level": row["confidence_level"],
            }
            for row in summary_rows
        ]
    )
    return results_dict, summary_df


def run_sensitivity_grid(
    df: pd.DataFrame,
    grid_config: dict[str, Any],
    fossil_mode: str,
    fossil_assumptions: dict[str, Any],
    tech_table: pd.DataFrame | None,
) -> pd.DataFrame:
    """Run the required sensitivity matrix over SMR and PV assumptions."""
    results: list[dict[str, Any]] = []
    for modules, min_fraction, ramp_rate, battery_case, pv_multiplier in product(
        grid_config["modules"],
        grid_config["min_output_fractions"],
        grid_config["ramp_rates"],
        grid_config["battery_sizes"],
        grid_config["pv_multipliers"],
    ):
        stress_df = apply_multipliers(
            df,
            load_mult=grid_config.get("load_multiplier", 1.0),
            pv_mult=pv_multiplier,
            wind_mult=grid_config.get("wind_multiplier", 1.0),
        )
        smr_config = SMRConfig(
            module_mw=float(grid_config.get("module_mw", 77.0)),
            modules=int(modules),
            min_output_fraction=float(min_fraction),
            ramp_rate_fraction_per_hour=float(ramp_rate),
            allow_module_shutdown=bool(grid_config.get("allow_module_shutdown", False)),
        )
        battery_config = BatteryConfig(
            power_mw=float(battery_case["power_mw"]),
            energy_mwh=float(battery_case["energy_mwh"]),
            round_trip_efficiency=float(grid_config.get("round_trip_efficiency", 0.90)),
            initial_soc_fraction=float(grid_config.get("initial_soc_fraction", 0.50)),
            min_soc_fraction=float(grid_config.get("min_soc_fraction", 0.05)),
            max_soc_fraction=float(grid_config.get("max_soc_fraction", 0.95)),
        )
        scenario_key = "S4" if battery_config.energy_mwh > 0 else "S3"
        run = run_all_scenarios(
            stress_df,
            ["S1", scenario_key],
            smr_config,
            battery_config,
            fossil_mode,
            fossil_assumptions,
            tech_table,
            availability_config=grid_config.get("availability_config"),
            flexible_config=grid_config.get("flexible_config"),
            reserve_options=grid_config.get("reserve_options"),
            grid_support_options=grid_config.get("grid_support_options"),
            cost_config=grid_config.get("cost_config"),
            score_weights=grid_config.get("score_weights"),
        )
        selected = run["summary_df"].iloc[-1].to_dict()
        selected.update(
            {
                "modules": modules,
                "min_output_fraction": min_fraction,
                "ramp_rate_fraction_per_hour": ramp_rate,
                "battery_power_mw": battery_case["power_mw"],
                "battery_energy_mwh": battery_case["energy_mwh"],
                "pv_multiplier": pv_multiplier,
                "availability_factor": getattr(grid_config.get("availability_config"), "availability_factor", 1.0),
                "outage_days_per_module": getattr(grid_config.get("availability_config"), "outage_days_per_module", 0),
            }
        )
        results.append(selected)
    return pd.DataFrame(results)

"""Predefined scenario categories and thesis-grade scenario presets."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any


SCENARIO_CATEGORIES: dict[str, dict[str, Any]] = {
    "baseline_reference": {
        "display_name": "Baseline and Reference Scenarios",
        "description": "Measured and reference scenarios used to understand the real 2025 Cyprus electricity system and the basic RES + fossil case.",
        "scenario_keys": ["S0_REAL_BASELINE", "S1_RES_FOSSIL_REFERENCE", "S1B_RES_FOSSIL_BATTERY_ONLY"],
    },
    "smr_operating_strategy": {
        "display_name": "SMR Operating Strategy Scenarios",
        "description": "Scenarios comparing whether an SMR should operate as a constant baseload generator or as a flexible load-following generator.",
        "scenario_keys": ["S2_4MODULE_SMR_BASELOAD", "S3_4MODULE_SMR_LOAD_FOLLOWING", "S4_4MODULE_SMR_LOAD_FOLLOWING_BATTERY"],
    },
    "smr_size_sensitivity": {
        "display_name": "SMR Size Sensitivity Scenarios",
        "description": "Scenarios testing different numbers of SMR modules to examine what plant size may better fit the Cyprus system.",
        "scenario_keys": ["S5A_SMALL_SMR_2_MODULES", "S5B_MEDIUM_SMR_4_MODULES", "S5C_LARGE_SMR_6_MODULES"],
    },
    "high_pv_future": {
        "display_name": "High-PV Future Scenarios",
        "description": "Future PV penetration stress-test scenarios using measured 2025 profiles scaled to higher PV levels.",
        "scenario_keys": ["S6A_MODERATE_PV_GROWTH", "S6B_HIGH_PV_GROWTH", "S6C_EXTREME_PV_STRESS_TEST"],
    },
    "flexible_demand": {
        "display_name": "Flexible Demand Scenarios",
        "description": "Scenarios testing whether surplus low-carbon electricity can be diverted to desalination or hydrogen instead of being curtailed.",
        "scenario_keys": ["S7A_SMR_DESALINATION_FLEXIBILITY", "S7B_SMR_HYDROGEN_FLEXIBILITY", "S7C_SMR_BATTERY_FLEXIBLE_DEMAND"],
    },
    "smr_flexibility_sensitivity": {
        "display_name": "SMR Flexibility Sensitivity Scenarios",
        "description": "Scenarios testing whether results depend on assumptions about SMR minimum output and ramping capability.",
        "scenario_keys": ["S8A_CONSERVATIVE_SMR_FLEXIBILITY", "S8B_REFERENCE_SMR_FLEXIBILITY", "S8C_OPTIMISTIC_SMR_FLEXIBILITY"],
    },
    "custom": {
        "display_name": "Custom Scenario",
        "description": "User-defined exploratory scenario where all assumptions can be manually edited.",
        "scenario_keys": ["CUSTOM_USER_DEFINED"],
    },
}


def _preset(
    *,
    key: str,
    id: str,
    display_name: str,
    short_name: str,
    category_key: str,
    description: str,
    purpose: str,
    measured_or_simulated: str,
    confidence_level: str,
    assumption_lock_state: str,
    operation_mode: str,
    pv_case_label: str,
    pv_multiplier: float,
    res_input_basis: str = "accepted",
    wind_multiplier: float = 1.0,
    load_multiplier: float = 1.0,
    smr_enabled: bool = False,
    smr_modules: int = 0,
    smr_module_mw: float = 77.0,
    smr_capacity_mw: float = 0.0,
    smr_operation_mode: str = "none",
    smr_min_output_fraction: float = 0.30,
    smr_ramp_rate_fraction_per_hour: float = 0.20,
    smr_availability_mode: str = "simple_factor",
    smr_availability_factor: float = 0.95,
    battery_enabled: bool = False,
    battery_power_mw: float = 0.0,
    battery_energy_mwh: float = 0.0,
    battery_inverter_mode: str = "energy_only",
    flexible_demand_enabled: bool = False,
    flexible_demand_type: str = "generic",
    flexible_demand_capacity_mw: float = 0.0,
    fossil_model_mode: str = "cyprus_technology_specific",
    cost_context_enabled: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "id": id,
        "display_name": display_name,
        "short_name": short_name,
        "category_key": category_key,
        "category_display_name": SCENARIO_CATEGORIES[category_key]["display_name"],
        "description": description,
        "purpose": purpose,
        "measured_or_simulated": measured_or_simulated,
        "confidence_level": confidence_level,
        "assumption_lock_state": assumption_lock_state,
        "operation_mode": operation_mode,
        "pv_case_label": pv_case_label,
        "pv_multiplier": pv_multiplier,
        "res_input_basis": res_input_basis,
        "wind_multiplier": wind_multiplier,
        "load_multiplier": load_multiplier,
        "smr_enabled": smr_enabled,
        "smr_modules": smr_modules,
        "smr_module_mw": smr_module_mw,
        "smr_capacity_mw": smr_capacity_mw,
        "smr_operation_mode": smr_operation_mode,
        "smr_min_output_fraction": smr_min_output_fraction,
        "smr_ramp_rate_fraction_per_hour": smr_ramp_rate_fraction_per_hour,
        "smr_availability_mode": smr_availability_mode,
        "smr_availability_factor": smr_availability_factor,
        "battery_enabled": battery_enabled,
        "battery_power_mw": battery_power_mw,
        "battery_energy_mwh": battery_energy_mwh,
        "battery_inverter_mode": battery_inverter_mode,
        "flexible_demand_enabled": flexible_demand_enabled,
        "flexible_demand_type": flexible_demand_type,
        "flexible_demand_capacity_mw": flexible_demand_capacity_mw,
        "fossil_model_mode": fossil_model_mode,
        "cost_context_enabled": cost_context_enabled,
        "notes": notes,
    }


SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "S0_REAL_BASELINE": _preset(
        key="S0_REAL_BASELINE",
        id="S0",
        display_name="S0 - Real Cyprus 2025 Baseline",
        short_name="Real Baseline",
        category_key="baseline_reference",
        description="Measured 2025 Cyprus system operation.",
        purpose="Uses measured 2025 data to describe actual Cyprus system operation.",
        measured_or_simulated="Measured",
        confidence_level="High",
        assumption_lock_state="locked",
        operation_mode="real_baseline",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="accepted",
        fossil_model_mode="measured_conventional",
    ),
    "S1_RES_FOSSIL_REFERENCE": _preset(
        key="S1_RES_FOSSIL_REFERENCE",
        id="S1",
        display_name="S1 - RES + Fossil Reference",
        short_name="RES + Fossil",
        category_key="baseline_reference",
        description="Reference dispatch using measured demand and renewables.",
        purpose="PV and wind are used first; fossil generation covers remaining electricity demand.",
        measured_or_simulated="Simulated using measured demand and RES",
        confidence_level="Medium-High",
        assumption_lock_state="locked",
        operation_mode="res_fossil_reference",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="accepted",
    ),
    "S1B_RES_FOSSIL_BATTERY_ONLY": _preset(
        key="S1B_RES_FOSSIL_BATTERY_ONLY",
        id="S1B",
        display_name="S1B - RES + Fossil + Battery Only",
        short_name="Battery Only",
        category_key="baseline_reference",
        description="Battery-only reference case without SMR.",
        purpose="Tests whether battery storage alone can reduce curtailment and fossil generation.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="battery_only",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        battery_enabled=True,
        battery_power_mw=100,
        battery_energy_mwh=400,
    ),
    "S2_4MODULE_SMR_BASELOAD": _preset(
        key="S2_4MODULE_SMR_BASELOAD",
        id="S2",
        display_name="S2 - 4-Module SMR Baseload",
        short_name="SMR Baseload",
        category_key="smr_operating_strategy",
        description="Constant-output 4-module SMR case.",
        purpose="Tests constant SMR output under measured 2025 PV and wind conditions.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_baseload",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="baseload",
        smr_min_output_fraction=1.0,
        smr_ramp_rate_fraction_per_hour=0.0,
    ),
    "S3_4MODULE_SMR_LOAD_FOLLOWING": _preset(
        key="S3_4MODULE_SMR_LOAD_FOLLOWING",
        id="S3",
        display_name="S3 - 4-Module SMR Load-Following",
        short_name="SMR Load-Following",
        category_key="smr_operating_strategy",
        description="Reference 4-module load-following SMR case.",
        purpose="Tests flexible SMR operation following residual electricity demand.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
    ),
    "S4_4MODULE_SMR_LOAD_FOLLOWING_BATTERY": _preset(
        key="S4_4MODULE_SMR_LOAD_FOLLOWING_BATTERY",
        id="S4",
        display_name="S4 - 4-Module SMR Load-Following + Battery",
        short_name="SMR + Battery",
        category_key="smr_operating_strategy",
        description="Reference 4-module load-following SMR with storage.",
        purpose="Tests flexible SMR operation supported by short-duration battery storage.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_battery",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        battery_enabled=True,
        battery_power_mw=100,
        battery_energy_mwh=400,
    ),
    "S5A_SMALL_SMR_2_MODULES": _preset(
        key="S5A_SMALL_SMR_2_MODULES",
        id="S5A",
        display_name="S5A - Small SMR Case: 2 Modules / 154 MW",
        short_name="Small SMR",
        category_key="smr_size_sensitivity",
        description="Small SMR sensitivity case.",
        purpose="Tests whether a smaller SMR plant better fits Cyprus demand and PV conditions.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=2,
        smr_capacity_mw=154,
        smr_operation_mode="load_following",
    ),
    "S5B_MEDIUM_SMR_4_MODULES": _preset(
        key="S5B_MEDIUM_SMR_4_MODULES",
        id="S5B",
        display_name="S5B - Medium SMR Case: 4 Modules / 308 MW",
        short_name="Medium SMR",
        category_key="smr_size_sensitivity",
        description="Medium SMR sensitivity case.",
        purpose="Reference SMR size case for Cyprus-scale analysis.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
    ),
    "S5C_LARGE_SMR_6_MODULES": _preset(
        key="S5C_LARGE_SMR_6_MODULES",
        id="S5C",
        display_name="S5C - Large SMR Case: 6 Modules / 462 MW",
        short_name="Large SMR",
        category_key="smr_size_sensitivity",
        description="Large SMR sensitivity case.",
        purpose="Tests whether a larger SMR plant reduces fossil generation but increases curtailment risk.",
        measured_or_simulated="Simulated",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=6,
        smr_capacity_mw=462,
        smr_operation_mode="load_following",
    ),
    "S6A_MODERATE_PV_GROWTH": _preset(
        key="S6A_MODERATE_PV_GROWTH",
        id="S6A",
        display_name="S6A - Moderate PV Growth: PV +25%",
        short_name="PV +25%",
        category_key="high_pv_future",
        description="Moderate future PV stress test.",
        purpose="Tests SMR operation under moderate future PV growth.",
        measured_or_simulated="Future stress-test",
        confidence_level="Medium-Low",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_battery",
        pv_case_label="Moderate PV Growth",
        pv_multiplier=1.25,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        battery_enabled=True,
        battery_power_mw=100,
        battery_energy_mwh=400,
    ),
    "S6B_HIGH_PV_GROWTH": _preset(
        key="S6B_HIGH_PV_GROWTH",
        id="S6B",
        display_name="S6B - High PV Growth: PV +50%",
        short_name="PV +50%",
        category_key="high_pv_future",
        description="High future PV stress test.",
        purpose="Tests SMR operation under high future PV penetration.",
        measured_or_simulated="Future stress-test",
        confidence_level="Medium-Low",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_battery",
        pv_case_label="High PV Growth",
        pv_multiplier=1.50,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        battery_enabled=True,
        battery_power_mw=100,
        battery_energy_mwh=400,
    ),
    "S6C_EXTREME_PV_STRESS_TEST": _preset(
        key="S6C_EXTREME_PV_STRESS_TEST",
        id="S6C",
        display_name="S6C - Extreme PV Stress Test: PV +100%",
        short_name="PV +100%",
        category_key="high_pv_future",
        description="Extreme PV doubling stress test.",
        purpose="Stress-tests the system under doubled PV production profile.",
        measured_or_simulated="Future stress-test",
        confidence_level="Low-Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_battery",
        pv_case_label="Extreme PV Stress Test",
        pv_multiplier=2.00,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        battery_enabled=True,
        battery_power_mw=200,
        battery_energy_mwh=800,
    ),
    "S7A_SMR_DESALINATION_FLEXIBILITY": _preset(
        key="S7A_SMR_DESALINATION_FLEXIBILITY",
        id="S7A",
        display_name="S7A - SMR + Desalination Flexibility",
        short_name="Desalination Flex",
        category_key="flexible_demand",
        description="SMR with desalination flexible demand.",
        purpose="Tests whether surplus low-carbon electricity can be diverted to desalination.",
        measured_or_simulated="Exploratory simulation",
        confidence_level="Low-Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_flexible_demand",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        flexible_demand_enabled=True,
        flexible_demand_type="desalination",
        flexible_demand_capacity_mw=100,
    ),
    "S7B_SMR_HYDROGEN_FLEXIBILITY": _preset(
        key="S7B_SMR_HYDROGEN_FLEXIBILITY",
        id="S7B",
        display_name="S7B - SMR + Hydrogen Flexibility",
        short_name="Hydrogen Flex",
        category_key="flexible_demand",
        description="SMR with hydrogen flexible demand.",
        purpose="Tests whether surplus low-carbon electricity can be diverted to hydrogen electrolysis.",
        measured_or_simulated="Exploratory simulation",
        confidence_level="Low-Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_flexible_demand",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        flexible_demand_enabled=True,
        flexible_demand_type="hydrogen",
        flexible_demand_capacity_mw=100,
    ),
    "S7C_SMR_BATTERY_FLEXIBLE_DEMAND": _preset(
        key="S7C_SMR_BATTERY_FLEXIBLE_DEMAND",
        id="S7C",
        display_name="S7C - SMR + Battery + Flexible Demand",
        short_name="SMR + Battery + Flex Demand",
        category_key="flexible_demand",
        description="SMR with storage and flexible demand.",
        purpose="Tests combined flexibility from SMR load-following, battery storage and flexible demand.",
        measured_or_simulated="Exploratory simulation",
        confidence_level="Low-Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following_battery_flexible_demand",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        battery_enabled=True,
        battery_power_mw=100,
        battery_energy_mwh=400,
        flexible_demand_enabled=True,
        flexible_demand_type="desalination",
        flexible_demand_capacity_mw=100,
    ),
    "S8A_CONSERVATIVE_SMR_FLEXIBILITY": _preset(
        key="S8A_CONSERVATIVE_SMR_FLEXIBILITY",
        id="S8A",
        display_name="S8A - Conservative SMR Flexibility",
        short_name="Conservative Flex",
        category_key="smr_flexibility_sensitivity",
        description="Conservative flexibility assumptions.",
        purpose="Tests low-flexibility SMR assumptions.",
        measured_or_simulated="Sensitivity test",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        smr_min_output_fraction=0.50,
        smr_ramp_rate_fraction_per_hour=0.10,
    ),
    "S8B_REFERENCE_SMR_FLEXIBILITY": _preset(
        key="S8B_REFERENCE_SMR_FLEXIBILITY",
        id="S8B",
        display_name="S8B - Reference SMR Flexibility",
        short_name="Reference Flex",
        category_key="smr_flexibility_sensitivity",
        description="Reference flexibility assumptions.",
        purpose="Reference SMR flexibility case.",
        measured_or_simulated="Sensitivity test",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        smr_min_output_fraction=0.30,
        smr_ramp_rate_fraction_per_hour=0.20,
    ),
    "S8C_OPTIMISTIC_SMR_FLEXIBILITY": _preset(
        key="S8C_OPTIMISTIC_SMR_FLEXIBILITY",
        id="S8C",
        display_name="S8C - Optimistic SMR Flexibility",
        short_name="Optimistic Flex",
        category_key="smr_flexibility_sensitivity",
        description="Optimistic flexibility assumptions.",
        purpose="Tests high-flexibility SMR assumptions.",
        measured_or_simulated="Sensitivity test",
        confidence_level="Medium",
        assumption_lock_state="locked",
        operation_mode="smr_load_following",
        pv_case_label="2025 Measured PV",
        pv_multiplier=1.0,
        res_input_basis="estimated_available",
        smr_enabled=True,
        smr_modules=4,
        smr_capacity_mw=308,
        smr_operation_mode="load_following",
        smr_min_output_fraction=0.20,
        smr_ramp_rate_fraction_per_hour=0.50,
    ),
    "CUSTOM_USER_DEFINED": _preset(
        key="CUSTOM_USER_DEFINED",
        id="CUSTOM",
        display_name="Custom Scenario - User-defined Assumptions",
        short_name="Custom",
        category_key="custom",
        description="User-defined custom scenario.",
        purpose="Allows manual adjustment of all model assumptions.",
        measured_or_simulated="User-defined",
        confidence_level="Depends on assumptions",
        assumption_lock_state="editable",
        operation_mode="custom",
        pv_case_label="Custom PV Multiplier",
        pv_multiplier=1.0,
    ),
}


CORE_THESIS_SCENARIOS = [
    "S0_REAL_BASELINE",
    "S1_RES_FOSSIL_REFERENCE",
    "S2_4MODULE_SMR_BASELOAD",
    "S3_4MODULE_SMR_LOAD_FOLLOWING",
    "S4_4MODULE_SMR_LOAD_FOLLOWING_BATTERY",
]


def get_category_options() -> list[tuple[str, str]]:
    return [(key, value["display_name"]) for key, value in SCENARIO_CATEGORIES.items()]


def get_scenarios_for_category(category_key: str) -> list[dict[str, Any]]:
    return [SCENARIO_PRESETS[key] for key in SCENARIO_CATEGORIES[category_key]["scenario_keys"]]


def get_preset(preset_key: str) -> dict[str, Any]:
    return deepcopy(SCENARIO_PRESETS[preset_key])


def get_presets_by_keys(keys: list[str]) -> list[dict[str, Any]]:
    unique_keys = list(dict.fromkeys(keys))
    return [get_preset(key) for key in unique_keys]


def get_all_preset_options() -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    for category_key, category in SCENARIO_CATEGORIES.items():
        if category_key == "custom":
            continue
        for preset_key in category["scenario_keys"]:
            preset = SCENARIO_PRESETS[preset_key]
            options.append((preset_key, f"{category['display_name']} | {preset['display_name']}"))
    return options


def get_core_thesis_presets() -> list[dict[str, Any]]:
    return get_presets_by_keys(CORE_THESIS_SCENARIOS)


def apply_preset_to_config(preset: dict[str, Any], current_config: dict[str, Any] | None = None) -> dict[str, Any]:
    config = deepcopy(current_config or {})
    config.setdefault("simulation", {})
    config.setdefault("smr", {})
    config.setdefault("battery", {})
    config.setdefault("flexible_demand", {})
    config.setdefault("fossil", {})
    config.setdefault("cost", {})
    config.setdefault("reserve", {})
    config["simulation"]["pv_multiplier"] = preset["pv_multiplier"]
    config["simulation"]["wind_multiplier"] = preset["wind_multiplier"]
    config["simulation"]["load_multiplier"] = preset["load_multiplier"]
    config["simulation"]["res_input_basis"] = preset["res_input_basis"]
    config["smr"]["module_mw"] = preset["smr_module_mw"]
    config["smr"]["default_modules"] = preset["smr_modules"]
    config["smr"]["min_output_fraction"] = preset["smr_min_output_fraction"]
    config["smr"]["ramp_rate_fraction_per_hour"] = preset["smr_ramp_rate_fraction_per_hour"]
    config["smr"]["availability_mode"] = "factor" if preset["smr_availability_mode"] == "simple_factor" else preset["smr_availability_mode"]
    config["smr"]["availability_factor"] = preset["smr_availability_factor"]
    config["battery"]["power_mw"] = preset["battery_power_mw"]
    config["battery"]["energy_mwh"] = preset["battery_energy_mwh"]
    config["battery"]["battery_inverter_mode"] = preset["battery_inverter_mode"]
    config["flexible_demand"]["enabled"] = preset["flexible_demand_enabled"]
    config["flexible_demand"]["demand_type"] = preset["flexible_demand_type"]
    config["flexible_demand"]["capacity_mw"] = preset["flexible_demand_capacity_mw"]
    config["fossil"]["mode"] = "cyprus-fleet" if preset["fossil_model_mode"] == "cyprus_technology_specific" else preset["fossil_model_mode"]
    config["cost"]["enabled"] = preset["cost_context_enabled"]
    return config


def copy_preset_to_custom(preset_key: str) -> dict[str, Any]:
    preset = get_preset(preset_key)
    copied = deepcopy(preset)
    copied["key"] = "CUSTOM_USER_DEFINED"
    copied["id"] = "CUSTOM"
    copied["display_name"] = f"Custom based on {preset['id']} - {preset['short_name']}"
    copied["short_name"] = copied["display_name"]
    copied["category_key"] = "custom"
    copied["category_display_name"] = SCENARIO_CATEGORIES["custom"]["display_name"]
    copied["assumption_lock_state"] = "editable"
    copied["measured_or_simulated"] = "User-defined"
    copied["confidence_level"] = "Depends on assumptions"
    copied["notes"] = f"Copied from {preset['display_name']} on {datetime.now():%Y-%m-%d %H:%M:%S}."
    return copied


def preset_to_assumption_summary(preset: dict[str, Any]) -> dict[str, Any]:
    return {
        "Scenario ID": preset["id"],
        "Scenario Name": preset["display_name"],
        "Category": preset["category_display_name"],
        "Measured or Simulated": preset["measured_or_simulated"],
        "Confidence Level": preset["confidence_level"],
        "PV Case": preset["pv_case_label"],
        "RES Input Basis": preset["res_input_basis"],
        "PV Multiplier": preset["pv_multiplier"],
        "Wind Multiplier": preset["wind_multiplier"],
        "Load Multiplier": preset["load_multiplier"],
        "SMR Enabled": preset["smr_enabled"],
        "SMR Modules": preset["smr_modules"],
        "SMR Capacity (MW)": preset["smr_capacity_mw"],
        "SMR Operation Mode": preset["smr_operation_mode"],
        "SMR Minimum Output Fraction": preset["smr_min_output_fraction"],
        "SMR Ramp Rate Fraction per Hour": preset["smr_ramp_rate_fraction_per_hour"],
        "SMR Availability Mode": preset["smr_availability_mode"],
        "SMR Availability Factor": preset["smr_availability_factor"],
        "Battery Enabled": preset["battery_enabled"],
        "Battery Power (MW)": preset["battery_power_mw"],
        "Battery Energy (MWh)": preset["battery_energy_mwh"],
        "Battery Inverter Mode": preset["battery_inverter_mode"],
        "Flexible Demand Enabled": preset["flexible_demand_enabled"],
        "Flexible Demand Type": preset["flexible_demand_type"],
        "Flexible Demand Capacity (MW)": preset["flexible_demand_capacity_mw"],
        "Fossil Model Mode": preset["fossil_model_mode"],
        "Cost Context Enabled": preset["cost_context_enabled"],
        "Notes": preset["notes"],
    }


def validate_preset_integrity() -> list[str]:
    required_fields = {
        "key",
        "id",
        "display_name",
        "short_name",
        "category_key",
        "category_display_name",
        "description",
        "purpose",
        "measured_or_simulated",
        "confidence_level",
        "assumption_lock_state",
        "operation_mode",
        "pv_case_label",
        "pv_multiplier",
        "res_input_basis",
        "wind_multiplier",
        "load_multiplier",
        "smr_enabled",
        "smr_modules",
        "smr_module_mw",
        "smr_capacity_mw",
        "smr_operation_mode",
        "smr_min_output_fraction",
        "smr_ramp_rate_fraction_per_hour",
        "smr_availability_mode",
        "smr_availability_factor",
        "battery_enabled",
        "battery_power_mw",
        "battery_energy_mwh",
        "battery_inverter_mode",
        "flexible_demand_enabled",
        "flexible_demand_type",
        "flexible_demand_capacity_mw",
        "fossil_model_mode",
        "cost_context_enabled",
        "notes",
    }
    issues: list[str] = []
    ids_seen: set[str] = set()
    for key, preset in SCENARIO_PRESETS.items():
        missing = required_fields - set(preset)
        if missing:
            issues.append(f"{key} missing fields: {sorted(missing)}")
        if preset["id"] in ids_seen:
            issues.append(f"Duplicate scenario id detected: {preset['id']}")
        ids_seen.add(preset["id"])
    for category_key, category in SCENARIO_CATEGORIES.items():
        for preset_key in category["scenario_keys"]:
            if preset_key not in SCENARIO_PRESETS:
                issues.append(f"{preset_key} referenced by {category_key} is missing.")
    for preset_key in CORE_THESIS_SCENARIOS:
        if preset_key not in SCENARIO_PRESETS:
            issues.append(f"{preset_key} referenced by CORE_THESIS_SCENARIOS is missing.")
    return issues

"""Plain-language interpretation helpers for scenario results."""

from __future__ import annotations

import pandas as pd


def _scenario_col(summary_df: pd.DataFrame) -> str:
    if "scenario_name" in summary_df.columns:
        return "scenario_name"
    return "scenario"


def identify_best_scenarios(summary_df: pd.DataFrame) -> dict[str, str]:
    """Identify best-performing scenarios for key outcomes."""
    if summary_df is None or summary_df.empty:
        return {}
    name_col = _scenario_col(summary_df)
    best_overall_col = "weighted_total_score" if "weighted_total_score" in summary_df.columns else None
    return {
        "fossil_reduction": str(summary_df.sort_values("total_fossil_mwh").iloc[0][name_col]),
        "curtailment": str(summary_df.sort_values("total_curtailment_mwh").iloc[0][name_col]),
        "co2": str(summary_df.sort_values("total_co2_tonnes").iloc[0][name_col]),
        "peak_fossil": str(summary_df.sort_values("peak_fossil_needed_mw").iloc[0][name_col]),
        "res_utilisation": str(summary_df.sort_values("res_utilisation_percent", ascending=False).iloc[0][name_col]) if "res_utilisation_percent" in summary_df.columns else "Not available",
        "smr_utilisation": str(summary_df.sort_values("smr_utilisation_percent", ascending=False).iloc[0][name_col]) if "smr_utilisation_percent" in summary_df.columns else "Not available",
        "overall_balance": str(summary_df.sort_values(best_overall_col, ascending=False).iloc[0][name_col]) if best_overall_col else str(summary_df.sort_values(["total_fossil_mwh", "total_co2_tonnes", "total_curtailment_mwh"]).iloc[0][name_col]),
    }


def interpret_scenario_summary(summary_df: pd.DataFrame) -> str:
    """Generate a short main-finding statement."""
    best = identify_best_scenarios(summary_df)
    if not best:
        return "No scenario results are available yet."
    return (
        f"Under the selected assumptions, {best['fossil_reduction']} gives the lowest fossil generation requirement, "
        f"{best['curtailment']} gives the lowest renewable curtailment, and {best['co2']} gives the lowest estimated CO2 emissions."
    )


def generate_plain_language_findings(summary_df: pd.DataFrame) -> list[str]:
    """Generate plain-language scenario findings."""
    if summary_df is None or summary_df.empty:
        return []
    findings: list[str] = []
    name_col = _scenario_col(summary_df)
    by_name = {row[name_col]: row for _, row in summary_df.iterrows()}
    scenario_names = list(by_name)
    baseload_name = next((name for name in scenario_names if "Baseload" in name), None)
    flexible_name = next((name for name in scenario_names if "Load-Following" in name and "Battery" not in name), None)
    battery_name = next((name for name in scenario_names if "Battery" in name and "SMR" in name), None)
    if baseload_name and flexible_name:
        base = by_name[baseload_name]
        flex = by_name[flexible_name]
        if flex["total_fossil_mwh"] < base["total_fossil_mwh"]:
            findings.append(
                f"Under the selected assumptions, {flexible_name} reduces fossil generation compared with {baseload_name}, which suggests that load-following operation improves integration with PV and wind."
            )
    if battery_name and flexible_name:
        batt = by_name[battery_name]
        flex = by_name[flexible_name]
        if batt["total_curtailment_mwh"] < flex["total_curtailment_mwh"]:
            findings.append(
                f"In this model run, adding battery support to the flexible SMR case reduces renewable curtailment compared with the SMR-only load-following case."
            )
    if "smr_utilisation_percent" in summary_df.columns:
        top_util = summary_df.sort_values("smr_utilisation_percent", ascending=False).iloc[0]
        findings.append(
            f"The highest SMR utilisation occurs in {top_util[name_col]}, with an indicative utilisation of {top_util['smr_utilisation_percent']:.1f}%."
        )
    if "pv_case_label" in summary_df.columns and (summary_df["pv_case_label"] != "2025 Measured PV").any():
        stressed = summary_df[summary_df["pv_case_label"] != "2025 Measured PV"].sort_values("total_curtailment_mwh", ascending=False).iloc[0]
        findings.append(
            f"Future PV stress-test cases increase curtailment most strongly in {stressed[name_col]}, which shows how additional PV may increase the need for flexibility."
        )
    return findings


def generate_dashboard_findings(summary_df: pd.DataFrame, official_curtailment_summary: dict | None = None) -> list[str]:
    """Generate dashboard-specific findings in plain language."""
    if summary_df is None or summary_df.empty:
        return []
    findings = generate_plain_language_findings(summary_df)
    best = identify_best_scenarios(summary_df)
    findings.insert(0, f"Under the selected assumptions, {best.get('fossil_reduction', 'the leading scenario')} gives the lowest fossil generation requirement.")
    findings.insert(1, f"The results suggest that {best.get('co2', 'the leading scenario')} gives the lowest estimated CO2 emissions in this model run.")
    if official_curtailment_summary:
        findings.append(
            f"The official 2025 curtailment evidence indicates that the real system faced at least {official_curtailment_summary.get('total_curtailed_pv_energy_mwh', 0):,.0f} MWh of reported curtailed RES/PV energy, which supports the need for additional flexibility."
        )
    return findings


def generate_cautions(summary_df: pd.DataFrame) -> list[str]:
    """Generate plain-language cautions."""
    cautions = [
        "These findings depend on the selected technical assumptions and the 2025 Cyprus dataset used in the app.",
        "Fuel use and CO2 values are indicative estimates rather than measured plant-level observations.",
    ]
    if summary_df is not None and not summary_df.empty and "pv_case_label" in summary_df.columns and (summary_df["pv_case_label"] != "2025 Measured PV").any():
        cautions.append("Future PV cases are stress tests and should not be interpreted as measured historical operation.")
    if summary_df is not None and not summary_df.empty and (summary_df["total_curtailment_mwh"] > summary_df["total_res_mwh"] * 0.2).any():
        cautions.append("At least one scenario shows high renewable curtailment, which suggests oversupply or limited flexibility under those assumptions.")
    if summary_df is not None and not summary_df.empty and "smr_utilisation_percent" in summary_df.columns and (summary_df["smr_utilisation_percent"] < 40).any():
        cautions.append("At least one scenario has low SMR utilisation, which may indicate oversizing relative to system needs.")
    return cautions


def interpret_official_curtailment(curtailment_summary: dict) -> list[str]:
    if not curtailment_summary:
        return []
    findings = [
        f"The official 2025 curtailment data indicate that RES/PV curtailment was reported on {curtailment_summary.get('report_days', 0)} days.",
        f"Total officially curtailed RES/PV energy in the uploaded reports is {curtailment_summary.get('official_curtailed_res_pv_mwh', curtailment_summary.get('total_curtailed_pv_energy_mwh', 0)):,.0f} MWh.",
    ]
    if curtailment_summary.get("days_above_50_percent", 0) > 0:
        findings.append(
            f"{curtailment_summary.get('days_above_50_percent', 0)} reported days show curtailment rates above 50%, which suggests material operational restrictions during high-PV conditions."
        )
    findings.append("The official 2025 curtailment data indicate that curtailment was a recurring operational issue rather than an isolated event.")
    return findings


def interpret_curtailment_vs_scenarios(compare_df: pd.DataFrame) -> list[str]:
    if compare_df is None or compare_df.empty:
        return []
    best_match = compare_df.iloc[(compare_df["difference_mwh"].abs()).argmin()]
    lowest = compare_df.sort_values("simulated_curtailment_mwh").iloc[0]
    return [
        f"Under the selected assumptions, {best_match['scenario']} is closest in scale to the official 2025 RES/PV curtailment total.",
        f"The comparison indicates that {lowest['scenario']} produces the lowest simulated curtailment among the displayed scenarios.",
        "This does not prove exact operational replacement, because official curtailment reports and simulated surplus-curtailment outputs are related but not identical concepts.",
    ]


def check_result_consistency(summary_df: pd.DataFrame) -> list[str]:
    """Check for plain-language consistency warnings."""
    warnings: list[str] = []
    if summary_df is None or summary_df.empty:
        return warnings
    if (summary_df["curtailment_percent_of_available_res"] > 25).any():
        warnings.append("Renewable curtailment is very high in at least one scenario.")
    s1_rows = summary_df[summary_df.get("scenario_id", summary_df.get("scenario", pd.Series(dtype=str))).astype(str).str.contains("S1")]
    if not s1_rows.empty:
        s1_fossil = float(s1_rows.iloc[0]["total_fossil_mwh"])
        if (summary_df["total_fossil_mwh"] > s1_fossil).any():
            warnings.append("At least one scenario increases fossil generation relative to the reference case.")
    if summary_df["total_co2_tonnes"].isna().any():
        warnings.append("Some CO2 results are missing.")
    battery_rows = summary_df[summary_df.get("battery_enabled", False) == True] if "battery_enabled" in summary_df.columns else pd.DataFrame()
    if not battery_rows.empty and (battery_rows["total_battery_charge_mwh"] + battery_rows["total_battery_discharge_mwh"] == 0).any():
        warnings.append("A battery scenario shows no battery activity, so storage may not be affecting results.")
    return warnings

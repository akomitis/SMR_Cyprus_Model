"""Plain-language interpretation helpers for scenario results."""

from __future__ import annotations

import pandas as pd


def identify_best_scenarios(summary_df: pd.DataFrame) -> dict[str, str]:
    """Identify best-performing scenarios for key outcomes."""
    if summary_df is None or summary_df.empty:
        return {}
    best_overall_col = "weighted_total_score" if "weighted_total_score" in summary_df.columns else None
    return {
        "fossil_reduction": str(summary_df.sort_values("total_fossil_mwh").iloc[0]["scenario"]),
        "curtailment": str(summary_df.sort_values("total_curtailment_mwh").iloc[0]["scenario"]),
        "co2": str(summary_df.sort_values("total_co2_tonnes").iloc[0]["scenario"]),
        "peak_fossil": str(summary_df.sort_values("peak_fossil_needed_mw").iloc[0]["scenario"]),
        "overall_balance": str(summary_df.sort_values(best_overall_col, ascending=False).iloc[0]["scenario"]) if best_overall_col else str(summary_df.sort_values(["total_fossil_mwh", "total_co2_tonnes", "total_curtailment_mwh"]).iloc[0]["scenario"]),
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
    by_name = {row["scenario"]: row for _, row in summary_df.iterrows()}
    if "S3 Load-Following SMR" in by_name and "S1 RES + Fossil Reference" in by_name:
        s3 = by_name["S3 Load-Following SMR"]
        findings.append(f"Scenario S3 reduces fossil generation by {s3['fossil_reduction_vs_S1_mwh']:,.0f} MWh compared with the reference case.")
    if "S4 Load-Following SMR + Battery" in by_name:
        s4 = by_name["S4 Load-Following SMR + Battery"]
        findings.append(f"Scenario S4 suggests that SMR flexibility and storage together can reduce the annual fossil generation requirement to {s4['total_fossil_mwh']:,.0f} MWh in this dataset.")
    if "S6 Battery-Only Flexibility Case" in by_name and "S4 Load-Following SMR + Battery" in by_name:
        s6 = by_name["S6 Battery-Only Flexibility Case"]
        s4 = by_name["S4 Load-Following SMR + Battery"]
        better = "SMR + battery" if s4["total_fossil_mwh"] < s6["total_fossil_mwh"] else "battery-only"
        findings.append(f"Comparing storage alone against SMR plus storage, {better} performs better on fossil generation under the selected assumptions.")
    if "smr_utilisation_percent" in summary_df.columns:
        top_util = summary_df.sort_values("smr_utilisation_percent", ascending=False).iloc[0]
        findings.append(f"The highest SMR utilisation occurs in {top_util['scenario']}, with an indicative utilisation of {top_util['smr_utilisation_percent']:.1f}%.")
    return findings


def generate_cautions(summary_df: pd.DataFrame) -> list[str]:
    """Generate plain-language cautions."""
    cautions = [
        "These findings depend on the selected technical assumptions and the 2025 Cyprus dataset used in the app.",
        "Fuel use and CO2 values are indicative estimates rather than measured plant-level observations.",
    ]
    if summary_df is not None and not summary_df.empty and (summary_df["total_curtailment_mwh"] > summary_df["total_res_mwh"] * 0.2).any():
        cautions.append("At least one scenario shows high renewable curtailment, which suggests oversupply or limited flexibility under those assumptions.")
    if summary_df is not None and not summary_df.empty and "smr_utilisation_percent" in summary_df.columns and (summary_df["smr_utilisation_percent"] < 40).any():
        cautions.append("At least one scenario has low SMR utilisation, which may indicate oversizing relative to system needs.")
    return cautions


def check_result_consistency(summary_df: pd.DataFrame) -> list[str]:
    """Check for plain-language consistency warnings."""
    warnings: list[str] = []
    if summary_df is None or summary_df.empty:
        return warnings
    if (summary_df["curtailment_percent_of_available_res"] > 25).any():
        warnings.append("Renewable curtailment is very high in at least one scenario.")
    s1_rows = summary_df[summary_df["scenario"].astype(str).str.contains("S1")]
    if not s1_rows.empty:
        s1_fossil = float(s1_rows.iloc[0]["total_fossil_mwh"])
        if (summary_df["total_fossil_mwh"] > s1_fossil).any():
            warnings.append("At least one scenario increases fossil generation relative to the reference case.")
    if summary_df["total_co2_tonnes"].isna().any():
        warnings.append("Some CO2 results are missing.")
    battery_rows = summary_df[summary_df["scenario"].astype(str).str.contains("Battery")]
    if not battery_rows.empty and (battery_rows["total_battery_charge_mwh"] + battery_rows["total_battery_discharge_mwh"] == 0).any():
        warnings.append("A battery scenario shows no battery activity, so storage may not be affecting results.")
    return warnings

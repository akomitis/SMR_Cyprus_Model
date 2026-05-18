"""Plain-language interpretation helpers for scenario results."""

from __future__ import annotations

import pandas as pd


def identify_best_scenarios(summary_df: pd.DataFrame) -> dict[str, str]:
    """Identify best-performing scenarios for key outcomes."""
    if summary_df is None or summary_df.empty:
        return {}
    return {
        "fossil_reduction": str(summary_df.sort_values("total_fossil_mwh").iloc[0]["scenario"]),
        "curtailment": str(summary_df.sort_values("total_curtailment_mwh").iloc[0]["scenario"]),
        "co2": str(summary_df.sort_values("total_co2_tonnes").iloc[0]["scenario"]),
        "overall_balance": str(summary_df.sort_values(["total_fossil_mwh", "total_co2_tonnes", "total_curtailment_mwh"]).iloc[0]["scenario"]),
    }


def interpret_scenario_summary(summary_df: pd.DataFrame) -> str:
    """Generate a short main-finding statement."""
    best = identify_best_scenarios(summary_df)
    if not best:
        return "No scenario results are available yet."
    fossil = best["fossil_reduction"]
    co2 = best["co2"]
    if fossil == co2:
        return (
            f"In this simulation, {fossil} gives the lowest fossil generation requirement and the lowest estimated CO2 emissions. "
            "This suggests that, under the selected assumptions, that operating strategy performs most strongly on both indicators."
        )
    return (
        f"In this simulation, {fossil} gives the lowest fossil generation requirement, while {co2} gives the lowest estimated CO2 emissions. "
        "This suggests that the preferred strategy may depend on which outcome is prioritised."
    )


def generate_plain_language_findings(summary_df: pd.DataFrame) -> list[str]:
    """Generate plain-language scenario findings."""
    if summary_df is None or summary_df.empty:
        return []
    findings: list[str] = []
    by_name = {row["scenario"]: row for _, row in summary_df.iterrows()}
    if "S3 Load-Following SMR" in by_name and "S1 RES + Fossil Reference" in by_name:
        s3 = by_name["S3 Load-Following SMR"]
        findings.append(
            f"Scenario S3 reduces fossil generation by {s3['fossil_reduction_vs_S1_mwh']:,.0f} MWh compared with the reference case."
        )
    if "S4 Load-Following SMR + Battery" in by_name:
        s4 = by_name["S4 Load-Following SMR + Battery"]
        findings.append(
            f"Scenario S4 suggests that adding battery storage can help absorb surplus electricity, with renewable curtailment of {s4['total_curtailment_mwh']:,.0f} MWh under the selected assumptions."
        )
    if "S2 Baseload SMR" in by_name and "S3 Load-Following SMR" in by_name:
        s2 = by_name["S2 Baseload SMR"]
        s3 = by_name["S3 Load-Following SMR"]
        better = "S3 load-following" if s3["total_fossil_mwh"] < s2["total_fossil_mwh"] else "S2 baseload"
        findings.append(f"Comparing baseload and flexible SMR operation, {better} performs better on fossil generation in this dataset.")
    return findings


def generate_cautions(summary_df: pd.DataFrame) -> list[str]:
    """Generate plain-language cautions."""
    cautions = [
        "These findings apply only to the loaded dataset and the selected technical assumptions.",
        "Fuel use and CO2 values are indicative estimates rather than measured plant-level observations.",
    ]
    if summary_df is not None and not summary_df.empty and (summary_df["total_curtailment_mwh"] > summary_df["total_res_mwh"] * 0.2).any():
        cautions.append("At least one scenario shows high renewable curtailment, which should be interpreted carefully.")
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
            warnings.append("At least one SMR scenario increases fossil generation relative to the reference case.")
    if summary_df["total_co2_tonnes"].isna().any():
        warnings.append("Some CO2 results are missing.")
    s4_rows = summary_df[summary_df["scenario"].astype(str).str.contains("Battery")]
    if not s4_rows.empty and (s4_rows["total_battery_charge_mwh"] + s4_rows["total_battery_discharge_mwh"] == 0).any():
        warnings.append("A battery scenario shows no battery activity, so storage may not be affecting results.")
    return warnings
